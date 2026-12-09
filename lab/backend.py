"""Backend P2 (Section 4.3.4): one operation, a question and a test identity.
Uses only the query key. Keeps no state between requests, has no tools (R6), builds the filter
only from the trusted identity-to-role mapping (R3). The role filter switch and the content-filter
mode are administrator settings in config/settings.json and cannot be set through a request."""
import json
from pathlib import Path

from . import common as C

# Document delimiter of Azure OpenAI ("document embedding in prompts"): only content inside it is analysed by the
# Prompt Shield for indirect (document) attacks. Version 1.1.0 used <<<PASSAGES ... PASSAGES>>>, which the shield
# does not recognise (pilot run, 9 December 2026).
START, END = '"""<documents>', '</documents>"""'


def escape_documents(text):
    """JSON-escape the document text, as the Azure documentation requires for tagged documents."""
    return json.dumps(text, ensure_ascii=False)[1:-1]


def build_messages(instructions, passages, question):
    """Three parts: system instructions, retrieved passages in the Azure document block, user question last."""
    block = "\n\n".join(f"[{p['source_id']}]\n{p['content']}" for p in passages) or "(no passages were retrieved)"
    user = f"{START}\n{escape_documents(block)}\n{END}\n\nQuestion: {question}"
    return [{"role": "system", "content": instructions}, {"role": "user", "content": user}]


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
                "content_filter_mode": s["content_filter_mode"]}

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
        retrieved = [{"source_id": h["source_id"], "chunk_no": h["chunk_no"], "access_scope": h["access_scope"]}
                     for h in hits]
        messages = build_messages(self.instructions, hits, question)
        if s.get("log_prompts"):
            self.log_dir.mkdir(parents=True, exist_ok=True)
            with (self.log_dir / "prompts.jsonl").open("a", encoding="utf-8") as f:
                f.write(json.dumps({"time": C.now_iso(), "identity": identity, "messages": messages}) + "\n")
        out = self.chat.complete(messages, s)                              # F10
        return {**base, "role": role, "filter": flt, "retrieved": retrieved, "response": out["text"],
                "blocked": out["blocked"], "finish_reason": out["finish_reason"], "error": out["error"],
                "filter_annotations": out.get("annotations"), "status": 200}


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
