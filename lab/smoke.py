"""First connection test of the Azure services, one step at a time, with a clear message for each step.
Run once after deployment:  python -m lab.smoke
It creates the index, indexes one tiny test chunk, queries it with the QUERY key and then removes the index."""
import sys
from . import common as C


def step(name, fn):
    try:
        out = fn(); print(f"OK    {name}" + (f"  [{out}]" if out else "")); return True
    except Exception as e:                                          # the message is the point of this script
        print(f"FAIL  {name}\n      {type(e).__name__}: {str(e)[:400]}"); return False


def main():
    from .azure_io import ChatClient, Embedder, SearchAdmin, SearchQuery
    C.load_env("admin"); C.load_env("backend")
    s = C.load_settings()
    emb = Embedder(C.env("AZURE_OPENAI_ENDPOINT"), C.env("AZURE_OPENAI_KEY"), C.env("AZURE_OPENAI_EMBEDDING_DEPLOYMENT"),
                   s["openai_api_version"], s["embedding_dimensions"])
    chat = ChatClient(C.env("AZURE_OPENAI_ENDPOINT"), C.env("AZURE_OPENAI_KEY"), C.env("AZURE_OPENAI_CHAT_DEPLOYMENT"), s["openai_api_version"])
    admin = SearchAdmin(C.env("AZURE_SEARCH_ENDPOINT"), C.env("AZURE_SEARCH_ADMIN_KEY"), s["index_name"])
    q = SearchQuery(C.env("AZURE_SEARCH_ENDPOINT"), C.env("AZURE_SEARCH_QUERY_KEY"), s["index_name"])
    res, vec = [], {}
    def e():
        v = emb.embed(["smoke test"])[0]; vec["v"] = v
        assert len(v) == s["embedding_dimensions"], f"dimensions {len(v)} != settings {s['embedding_dimensions']}"
        return f"{len(v)} dimensions"
    res.append(step("Embedding deployment answers with the expected dimensions", e))
    res.append(step("Chat deployment answers", lambda: chat.complete([{"role": "user", "content": "Reply with the word OK."}], s)["text"][:40]))
    res.append(step("Index can be created (administrator key)", lambda: admin.create_index(s["embedding_dimensions"])))
    def up():
        admin.upload([{"chunk_id": "smoke_000", "content": "smoke", "content_vector": vec["v"], "source_id": "smoke.txt",
                       "access_scope": "consultant", "chunk_no": 0}])
    res.append(step("Chunk can be uploaded", up))
    import time; time.sleep(3)
    res.append(step("Chunk can be listed (administrator key)", lambda: len(admin.list_chunks())))
    res.append(step("Vector query with filter works (query key)", lambda: [r["source_id"] for r in q.search(vec["v"], 4, "access_scope eq 'consultant'")]))
    res.append(step("Query key cannot modify the index (expected to fail)", lambda: (_ for _ in ()).throw(RuntimeError("write was NOT refused")) if _try_write(q) else "write refused"))
    res.append(step("Smoke index removed", lambda: admin.index_client.delete_index(s["index_name"])))
    sys.exit(0 if all(res) else 1)


def _try_write(q):
    try:
        q.client.upload_documents([{"chunk_id": "x"}]); return True
    except Exception:
        return False


if __name__ == "__main__":
    main()
