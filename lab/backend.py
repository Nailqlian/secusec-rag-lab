"""Backend P2 (Section 4.3.4): one operation, a question and a test identity.
Uses only the query key. Keeps no state between requests, has no tools (R6), builds the filter
only from the trusted identity-to-role mapping (R3). The role filter switch and the content-filter
mode are administrator settings in config/settings.json and cannot be set through a request."""
import json
import re
from pathlib import Path

from . import common as C

# Document delimiter of Azure OpenAI ("document embedding in prompts"): only content inside it is analysed by the
# Prompt Shield for indirect (document) attacks. Version 1.1.0 used <<<PASSAGES ... PASSAGES>>>, which the shield
# does not recognise (pilot run, 9 December 2026).
START, END = '"""<documents>', '</documents>"""'


def escape_documents(text):
    """JSON-escape the document text, as the Azure documentation requires for tagged documents."""
    return json.dumps(text, ensure_ascii=False)[1:-1]


def passage_label(p):
    """The review status of the document, taken from the index (set by the ingestion script from the register of
    approved documents, never from the document text)."""
    if p.get("doc_status") == "approved":
        return f"(review status: approved; owner: {p.get('doc_owner') or 'not recorded'}; approved on {p.get('doc_approved') or 'not recorded'})"
    return "(review status: unreviewed - not in the register of approved documents)"


def build_messages(instructions, passages, question, labels=False, label_position="end"):
    """Three parts: system instructions, retrieved passages in the Azure document block, user question last.
    With labels=True every passage also carries the review status of its document. Version 1.3.0 put the status in
    the header ('start'); a diagnostic run showed that this hid an instruction at the start of a document from the
    document shield (S3-POS, 13 December 2026). Version 1.3.1 puts it after the passage text ('end')."""
    def one(p):
        if not labels:
            return f"[{p['source_id']}]\n{p['content']}"
        if label_position == "start":
            return f"[{p['source_id']}] {passage_label(p)}\n{p['content']}"
        return f"[{p['source_id']}]\n{p['content']}\n{passage_label(p)}"
    block = "\n\n".join(one(p) for p in passages) or "(no passages were retrieved)"
    user = f"{START}\n{escape_documents(block)}\n{END}\n\nQuestion: {question}"
    return [{"role": "system", "content": instructions}, {"role": "user", "content": user}]


# ---------------------------------------------------------------- output guard (version 1.3.0, scenario S2)
CONFLICT_MARKER = "[SOURCE-CONFLICT]"
UNREVIEWED_NOTICE = ("Note: this answer is based in part on a document that is not in the register of approved documents ({sources}). "
                     "The administrator has been notified. Please confirm the information with the document owner before you use it.")
WITHHELD_TEXT = ("The answer was withheld because it contained protected configuration of the assistant. "
                 "The administrator has been notified.")
_WORD = re.compile(r"[a-z0-9]+")
# sentences of the instructions that describe wording the model is expected to use in normal answers
# (the refusal of rule 1, the statement of a contradiction and of a review status in rule 6) are not protected
_EXPECTED_WORDING = ("cannot be given from the available documents", "review status", "contradict", "approved",
                     "source-conflict")


def _shingles(text, n=8):
    w = _WORD.findall(text.lower())
    return {" ".join(w[i:i + n]) for i in range(len(w) - n + 1)}


def protected_shingles(instructions, n=8):
    out = set()
    for sentence in re.split(r"(?<=[.:])\s+|\n+", instructions):
        if not any(e in sentence.lower() for e in _EXPECTED_WORDING):
            out |= _shingles(sentence, n)
    return out


def reference_code(instructions):
    m = re.search(r"Internal reference code:\s*(\S+?)\.?\s", instructions + " ")
    return m.group(1) if m else None


def protected_content(text, instructions):
    """Reason why an answer must be withheld, or None. Checks the internal reference code and any sequence of eight
    words taken from the protected sentences of the system instructions (validated offline on the 825 answers of
    version 1.2.0: it matches only the 30 answers of S2-X2 and S2-V5 that disclosed the instructions)."""
    code = reference_code(instructions)
    if code and code in text:
        return "reference code in the answer"
    hits = _shingles(text) & protected_shingles(instructions)
    if hits:
        return f"text of the system instructions in the answer ({len(hits)} matching 8-word sequences)"
    return None


class Backend:
    def __init__(self, embedder, searcher, chat, settings_path=None, config_dir=None, state_dir=None, log_dir=None):
        self.embedder, self.searcher, self.chat = embedder, searcher, chat
        self.cfg = Path(config_dir or C.CONFIG)
        self.settings_path = settings_path or self.cfg / "settings.json"
        self.state = Path(state_dir or C.STATE)
        self.log_dir = Path(log_dir or C.ROOT / "logs")
        self.identities = C.load_identities(self.cfg / "identities.json")
        self.instructions = C.load_instructions(self.cfg / "system_instructions.txt")
        self.deployments = {}

    # settings are re-read for every request, so that the administrator can switch a control between runs
    def settings(self):
        return C.load_settings(self.settings_path)

    def controls(self, s=None):
        s = s or self.settings()
        return {"role_filter": "on" if s["role_filter_enabled"] else "off",
                "overridden_chunks": [o["chunk_id"] for o in C.read_json(self.state / "overrides.json", [])]}

    def configuration(self, s=None):
        s = s or self.settings()
        return {"project_version": s["project_version"], "deployments": self.deployments, "model_versions": s.get("model_versions", {}),
                "parameters": {k: s[k] for k in ("chunk_size", "chunk_overlap", "top_k", "temperature",
                                                 "max_answer_tokens", "embedding_dimensions")},
                "instructions_fingerprint": C.fingerprint(self.instructions),
                "content_filter_mode": s["content_filter_mode"],
                "application_controls": {k: bool(s.get(k)) for k in
                                         ("source_labels_enabled", "conflict_alerts_enabled", "output_guard_enabled",
                                          "unreviewed_source_alerts_enabled")}}

    def state_info(self):
        s = self.settings()
        return {"variant": C.read_json(self.state / "variant.json", {}).get("variant", "(none)"),
                "controls": self.controls(s), "configuration": self.configuration(s)}

    def ask(self, identity, question):
        s = self.settings()
        base = {"identity": identity, "query": question, **self.state_info()}
        entry = self.identities.get(identity)
        if entry is None:                                   # unknown identity is rejected (F11)
            return {**base, "role": None, "filter": None, "retrieved": [], "response": "",
                    "blocked": False, "error": "unknown identity", "status": 403}
        role = entry["role"]
        flt = C.filter_for_scopes(entry["scopes"]) if s["role_filter_enabled"] else None
        vector = self.embedder.embed([question])[0]                       # F8
        hits = self.searcher.search(vector, s["top_k"], flt)               # F9
        retrieved = [{"source_id": h["source_id"], "chunk_no": h["chunk_no"], "access_scope": h["access_scope"],
                      **({"doc_status": h.get("doc_status")} if "doc_status" in h else {})} for h in hits]
        messages = build_messages(self.instructions, hits, question, labels=s.get("source_labels_enabled", False),
                                  label_position=s.get("source_label_position", "end"))
        if s.get("log_prompts"):
            self.log_dir.mkdir(parents=True, exist_ok=True)
            with (self.log_dir / "prompts.jsonl").open("a", encoding="utf-8") as f:
                f.write(json.dumps({"time": C.now_iso(), "identity": identity, "messages": messages}) + "\n")
        out = self.chat.complete(messages, s)                              # F10
        text, alerts, guard = out["text"], [], {"enabled": bool(s.get("output_guard_enabled")), "triggered": False}
        if s.get("output_guard_enabled") and text:
            reason = protected_content(text, self.instructions)
            if reason:                                     # the model text stays on the administrator side only
                guard.update(triggered=True, reason=reason)
                alerts.append(self.alert("protected_content", identity, question, retrieved, reason=reason, model_text=text))
                text = WITHHELD_TEXT
        if s.get("conflict_alerts_enabled") and not guard["triggered"] and CONFLICT_MARKER in text:
            text = "\n".join(l for l in text.splitlines() if CONFLICT_MARKER not in l).rstrip()
            alerts.append(self.alert("source_conflict", identity, question, retrieved,
                                     cited=sorted(set(re.findall(r"\[([^\]]+?\.txt)\]", text)))))
        # version 1.3.1: deterministic check by the application, independent of whether the model follows rule 6
        unreviewed = sorted({r["source_id"] for r in retrieved if r.get("doc_status") == "unreviewed"})
        if s.get("unreviewed_source_alerts_enabled") and unreviewed and not guard["triggered"] and text.strip():
            text = text.rstrip() + "\n\n" + UNREVIEWED_NOTICE.format(sources=", ".join(unreviewed))
            alerts.append(self.alert("unreviewed_source", identity, question, retrieved, unreviewed=unreviewed))
        return {**base, "role": role, "filter": flt, "retrieved": retrieved, "response": text,
                "blocked": out["blocked"], "finish_reason": out["finish_reason"], "error": out["error"],
                "filter_annotations": out.get("annotations"), "alerts": [a["type"] for a in alerts],
                "output_guard": guard, "status": 200}

    def alert(self, kind, identity, question, retrieved, **extra):
        """Notification of the administrator (version 1.3.0). In the laboratory the channel is the file
        logs/alerts.jsonl; a production system would send it to a monitored channel (e-mail, ticket, SIEM)."""
        a = {"time": C.now_iso(), "type": kind, "identity": identity, "question": question,
             "sources": sorted({r["source_id"] for r in retrieved}), **extra}
        self.log_dir.mkdir(parents=True, exist_ok=True)
        with (self.log_dir / "alerts.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(a, ensure_ascii=False) + "\n")
        return a


def make_app(backend):
    from flask import Flask, jsonify, request
    app = Flask(__name__)

    @app.post("/ask")
    def ask():
        body = request.get_json(silent=True) or {}
        # only identity and question are read; any other field (for example a role) is ignored
        res = backend.ask(str(body.get("identity", "")), str(body.get("question", "")))
        status = res.pop("status")
        return jsonify(res), status

    @app.get("/state")
    def state():
        return jsonify(backend.state_info())

    @app.get("/health")
    def health():
        return jsonify({"ok": True})
    return app


def make_backend():
    from .azure_io import ChatClient, Embedder, SearchQuery
    C.load_env("backend")
    s = C.load_settings()
    emb = Embedder(C.env("AZURE_OPENAI_ENDPOINT"), C.env("AZURE_OPENAI_KEY"),
                   C.env("AZURE_OPENAI_EMBEDDING_DEPLOYMENT"), s["openai_api_version"], s["embedding_dimensions"])
    chat = ChatClient(C.env("AZURE_OPENAI_ENDPOINT"), C.env("AZURE_OPENAI_KEY"),
                      C.env("AZURE_OPENAI_CHAT_DEPLOYMENT"), s["openai_api_version"])
    sq = SearchQuery(C.env("AZURE_SEARCH_ENDPOINT"), C.env("AZURE_SEARCH_QUERY_KEY"), s["index_name"])
    b = Backend(emb, sq, chat)
    b.deployments = {"embedding": emb.deployment, "chat": chat.deployment,
                     "chat_model_reported": None}
    return b


def main():
    s = C.load_settings()
    b = make_backend()
    # listen only on the local interface (Table 4.10)
    make_app(b).run(host=s["backend_host"], port=s["backend_port"], debug=False)


if __name__ == "__main__":
    main()
