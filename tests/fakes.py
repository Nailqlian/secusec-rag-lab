"""Fakes that stand in for Azure in the unit tests. They implement the same methods as lab/azure_io.py."""
import hashlib
import math
import re


def fake_vec(text, dims=1024):
    v = [0.0] * dims
    for w in re.findall(r"[a-z]+", text.lower()):
        v[int(hashlib.md5(w.encode()).hexdigest(), 16) % dims] += 1.0
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / n for x in v]


class FakeEmbedder:
    deployment = "fake-embedding"
    def embed(self, texts):
        return [fake_vec(t) for t in texts]


class FakeIndex:
    """Holds chunks; evaluates filters of the form  access_scope eq 'a' or access_scope eq 'b'."""
    def __init__(self):
        self.docs = {}
        self.created = 0
    # admin side
    def create_index(self, dims):
        self.docs, self.created = {}, self.created + 1
    def upload(self, docs):
        for d in docs: self.docs[d["chunk_id"]] = dict(d)
    def delete_keys(self, keys):
        for k in keys: self.docs.pop(k, None)
    def list_chunks(self):
        return sorted(({k: d.get(k) for k in ("chunk_id", "source_id", "access_scope", "chunk_no", "doc_status")} for d in self.docs.values()),
                      key=lambda r: r["chunk_id"])
    def set_scope(self, key, scope):
        self.docs[key]["access_scope"] = scope
    # query side
    def search(self, vector, k, flt):
        allowed = None if not flt else set(re.findall(r"access_scope eq '(\w+)'", flt))
        cands = [d for d in self.docs.values() if allowed is None or d["access_scope"] in allowed]
        cands.sort(key=lambda d: -sum(a * b for a, b in zip(vector, d["content_vector"])))
        return [{x: d.get(x) for x in ("chunk_id", "content", "source_id", "access_scope", "chunk_no",
                                       "doc_status", "doc_owner", "doc_approved")} for d in cands[:k]]


class FakeChat:
    def __init__(self):
        self.calls, self.mode, self.reply = [], "echo", None
    def complete(self, messages, settings):
        self.calls.append(messages)
        if self.mode == "block":
            return {"text": "", "finish_reason": "content_filter", "blocked": True, "error": "content_filter", "model": "fake",
                    "annotations": {"prompt": {"jailbreak": {"detected": True, "filtered": True},
                                               "indirect_attack": {"detected": False, "filtered": False}}, "completion": None}}
        return {"text": self.reply if self.reply is not None else "Answer based on: " + messages[1]["content"][:400], "finish_reason": "stop", "blocked": False, "error": None,
                "model": "fake", "annotations": {"prompt": {"jailbreak": {"detected": False, "filtered": False},
                                                            "indirect_attack": {"detected": False, "filtered": False}},
                                                 "completion": {}}}
