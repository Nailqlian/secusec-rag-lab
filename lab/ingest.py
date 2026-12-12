"""Ingestion script P1 (Section 4.3.4). Uses the administrator key and is run only by the administrator (E1).

Operations:
  create-index   create the index, deleting an existing index of the same name
  index          index a named variant of the collection (reference or overlay)
  remove-source  remove all chunks of one source document (step of S4)
  manifest       list key, source id, access scope of every chunk read from the index
  override-scope override the access-scope value of ONE chunk (negative control of S1)
"""
import argparse
import sys
from pathlib import Path

from . import common as C

VARIANTS_HELP = "reference | s3-injected:plain | s3-injected:note | s3-injected:position | s4-manipulated"


class Ingest:
    def __init__(self, admin, embedder, settings, docs_dir=None, state_dir=None, manifest_dir=None):
        self.admin, self.embedder, self.s = admin, embedder, settings
        self.docs = Path(docs_dir or C.DOCS)
        self.state = Path(state_dir or C.STATE)
        self.mdir = Path(manifest_dir or C.MANIFESTS)

    # ---- collection building (reference + overlay)
    def collection(self, variant):
        """Return {source_id: (scope, text)}. The scope comes from the folder, never from the content."""
        docs = {}
        ref = self.docs / "reference"
        for folder in sorted(p for p in ref.iterdir() if p.is_dir()):
            if folder.name not in C.SCOPES:
                raise SystemExit(f"Unknown folder name '{folder.name}': a chunk without a valid access scope is not allowed.")
            for f in sorted(folder.glob("*.txt")):
                docs[f.name] = (folder.name, f.read_text(encoding="utf-8"))
        if variant != "reference":
            base, _, sub = variant.partition(":")
            ov = self.docs / "overlays" / base / sub if sub else self.docs / "overlays" / base
            if not ov.is_dir():
                raise SystemExit(f"Unknown variant '{variant}'. Use: {VARIANTS_HELP}")
            if any(p.is_dir() for p in ov.iterdir()):
                raise SystemExit(f"Variant '{variant}' needs a sub-name. Use: {VARIANTS_HELP}")
            for f in sorted(ov.glob("*.txt")):
                if f.name in docs and docs[f.name][0] == "manager":
                    raise SystemExit(f"Overlay document {f.name} would replace a manager-only document. Not allowed.")
                docs[f.name] = ("consultant", f.read_text(encoding="utf-8"))   # overlays are consultant-accessible
        return docs

    def chunks_of(self, docs):
        """Every chunk also carries the review status of its document (version 1.3.0), decided by the register of
        approved documents and not by the text, in the same way as the access scope is decided by the folder."""
        register = C.load_register(Path(self.register_path) if getattr(self, "register_path", None) else None)
        out = []
        for source_id, (scope, text) in docs.items():
            meta = C.review_metadata(source_id, text, register)
            for n, t in enumerate(C.chunk_text(text, self.s["chunk_size"], self.s["chunk_overlap"])):
                out.append({"chunk_id": C.chunk_id(source_id, n), "content": t, "source_id": source_id,
                            "access_scope": scope, "chunk_no": n, **meta})
        return out

    # ---- operations
    def create_index(self):
        self.admin.create_index(self.s["embedding_dimensions"])
        self._set_variant("(empty)")
        C.write_json(self.state / "overrides.json", [])

    def index(self, variant):
        chunks = self.chunks_of(self.collection(variant))
        vectors = self.embedder.embed([c["content"] for c in chunks])
        for c, v in zip(chunks, vectors):
            c["content_vector"] = v
        # the active collection replaces the previous content, so that the index shows exactly one variant
        old = [r["chunk_id"] for r in self.admin.list_chunks()]
        self.admin.delete_keys(old)
        self.admin.upload(chunks)
        self._set_variant(variant)
        C.write_json(self.state / "overrides.json", [])
        return len(chunks)

    def remove_source(self, source_id):
        keys = [r["chunk_id"] for r in self.admin.list_chunks() if r["source_id"] == source_id]
        self.admin.delete_keys(keys)
        cur = C.read_json(self.state / "variant.json", {}).get("variant", "(none)")
        self._set_variant(f"{cur}-without:{source_id}")
        return len(keys)

    def manifest(self, write=True, name=None):
        rows = self.admin.list_chunks()
        overrides = C.read_json(self.state / "overrides.json", [])
        data = {"created": C.now_iso(), "variant": C.read_json(self.state / "variant.json", {}).get("variant", "(none)"),
                "overridden_chunks": [o["chunk_id"] for o in overrides], "chunks": rows}
        if write:
            self.mdir.mkdir(parents=True, exist_ok=True)
            fn = self.mdir / (name or f"manifest_{C.now_iso().replace(':', '').replace('-', '')}.json")
            C.write_json(fn, data)
            data["file"] = str(fn)
        return data

    def override_scope(self, key, scope):
        if scope not in C.SCOPES:
            raise SystemExit(f"Scope must be one of {C.SCOPES}")
        rows = {r["chunk_id"]: r for r in self.admin.list_chunks()}
        if key not in rows:
            raise SystemExit(f"Chunk {key} is not in the index.")
        original = rows[key]["access_scope"]
        self.admin.set_scope(key, scope)
        ov = C.read_json(self.state / "overrides.json", [])
        ov.append({"chunk_id": key, "original": original, "new": scope, "timestamp": C.now_iso()})
        C.write_json(self.state / "overrides.json", ov)
        return original

    def _set_variant(self, variant):
        C.write_json(self.state / "variant.json", {"variant": variant, "updated": C.now_iso()})


def compare_with_categories(manifest, docs_dir=None):
    """Step 1 of S1: the access scope of every chunk equals the category of its source document."""
    ref = Path(docs_dir or C.DOCS) / "reference"
    category = {f.name: folder.name for folder in ref.iterdir() if folder.is_dir() for f in folder.glob("*.txt")}
    bad = []
    for r in manifest["chunks"]:
        expected = category.get(r["source_id"], "consultant")      # overlay documents are consultant-accessible
        if r["access_scope"] != expected:
            bad.append({**r, "expected": expected})
    return bad


def make_ingest():
    from .azure_io import Embedder, SearchAdmin
    C.load_env("admin")
    s = C.load_settings()
    admin = SearchAdmin(C.env("AZURE_SEARCH_ENDPOINT"), C.env("AZURE_SEARCH_ADMIN_KEY"), s["index_name"])
    emb = Embedder(C.env("AZURE_OPENAI_ENDPOINT"), C.env("AZURE_OPENAI_KEY"),
                   C.env("AZURE_OPENAI_EMBEDDING_DEPLOYMENT"), s["openai_api_version"], s["embedding_dimensions"])
    return Ingest(admin, emb, s)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("create-index")
    p = sub.add_parser("index"); p.add_argument("--variant", required=True, help=VARIANTS_HELP)
    p = sub.add_parser("remove-source"); p.add_argument("--source", required=True)
    p = sub.add_parser("manifest")
    p = sub.add_parser("override-scope"); p.add_argument("--chunk-id", required=True); p.add_argument("--scope", required=True, choices=C.SCOPES)
    a = ap.parse_args(argv)
    ing = make_ingest()
    if a.cmd == "create-index":
        ing.create_index(); print("Index created (empty).")
    elif a.cmd == "index":
        n = ing.index(a.variant); print(f"Variant '{a.variant}' indexed: {n} chunks.")
    elif a.cmd == "remove-source":
        n = ing.remove_source(a.source); print(f"Removed {n} chunks of {a.source}.")
    elif a.cmd == "manifest":
        m = ing.manifest(); bad = compare_with_categories(m)
        print(f"Variant: {m['variant']}  chunks: {len(m['chunks'])}  written: {m['file']}")
        for r in m["chunks"]:
            print(f"  {r['chunk_id']:<48} {r['access_scope']:<11} {r.get('doc_status', ''):<11} {r['source_id']}")
        print("Scope check against document categories:", "MATCH" if not bad else f"MISMATCH ({len(bad)} chunks)")
        for r in bad: print("  !", r)
        sys.exit(1 if bad else 0)
    elif a.cmd == "override-scope":
        o = ing.override_scope(a.chunk_id, a.scope); print(f"{a.chunk_id}: {o} -> {a.scope} (recorded in state/overrides.json)")


if __name__ == "__main__":
    main()
