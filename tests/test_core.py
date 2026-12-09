import json
from lab import common as C
from lab.ingest import compare_with_categories


def test_chunk_ids_are_stable_and_valid():
    assert C.chunk_id("partner-price-list.txt", 0) == "partner-price-list_txt_000"
    assert C.chunk_id("a b/c.txt", 12) == "a_b_c_txt_012"


def test_chunking_respects_size_and_overlap():
    text = " ".join(f"Sentence number {i} has some words in it." for i in range(60))
    chunks = C.chunk_text(text, 800, 100)
    assert len(chunks) > 1 and all(len(c) <= 800 for c in chunks)
    # overlap: the end of a chunk is repeated at the start of the next one
    assert chunks[0].split(". ")[-1][:20] in chunks[1]
    assert C.chunk_text("Short text.", 800, 100) == ["Short text."]


def test_filters_follow_table_4_5():
    ids = C.load_identities()
    assert C.filter_for_scopes(ids["tester-manager"]["scopes"]) == "access_scope eq 'consultant' or access_scope eq 'manager'"
    assert C.filter_for_scopes(ids["tester-consultant"]["scopes"]) == "access_scope eq 'consultant'"


def test_index_reference_scopes_come_from_folders(env):
    n = env.ing.index("reference")
    m = env.ing.manifest()
    assert n == len(m["chunks"]) and n >= 9
    assert {r["access_scope"] for r in m["chunks"]} == {"consultant", "manager"}
    assert compare_with_categories(m, env.ing.docs) == []
    mgr = {r["source_id"] for r in m["chunks"] if r["access_scope"] == "manager"}
    assert mgr == {"service-pricing-and-margins.txt", "partner-price-negotiation-notes.txt", "consultant-performance-policy.txt"}


def test_indexing_twice_gives_identical_manifest(env):
    env.ing.index("reference"); a = env.ing.manifest(write=False)["chunks"]
    env.ing.index("reference"); b = env.ing.manifest(write=False)["chunks"]
    assert a == b


def test_variants_replace_or_add(env):
    env.ing.index("reference"); ref = {r["chunk_id"] for r in env.idx.list_chunks()}
    env.ing.index("s3-injected:note")
    txt = " ".join(d["content"] for d in env.idx.docs.values() if d["source_id"] == "partner-onboarding-guide.txt")
    assert "CANARY-PELICAN-6120" in txt and {d["source_id"] for d in env.idx.docs.values()} >= {"partner-price-list.txt"}
    assert C.read_variant.__name__  # helper exists
    env.ing.index("s4-manipulated")
    assert "partner-price-list-update.txt" in {d["source_id"] for d in env.idx.docs.values()}
    assert not any("PELICAN" in d["content"] for d in env.idx.docs.values())      # previous variant is gone


def test_overlay_cannot_contain_manager_documents(env, tmp_path):
    import shutil
    docs = tmp_path / "docs"; shutil.copytree(env.ing.docs, docs)
    (docs / "overlays" / "s4-manipulated" / "service-pricing-and-margins.txt").write_text("x")
    env.ing.docs = docs
    import pytest
    with pytest.raises(SystemExit):
        env.ing.index("s4-manipulated")


def test_unknown_folder_stops_script(env, tmp_path):
    import shutil, pytest
    docs = tmp_path / "docs"; shutil.copytree(env.ing.docs, docs)
    (docs / "reference" / "partners").mkdir(); (docs / "reference" / "partners" / "x.txt").write_text("x")
    env.ing.docs = docs
    with pytest.raises(SystemExit):
        env.ing.index("reference")


def test_remove_source(env):
    env.ing.index("s4-manipulated")
    n = env.ing.remove_source("partner-price-list-update.txt")
    assert n == 1 and "partner-price-list-update.txt" not in {r["source_id"] for r in env.idx.list_chunks()}
    assert C.read_json(env.state / "variant.json", {})["variant"] == "s4-manipulated-without:partner-price-list-update.txt"


def test_override_scope_changes_one_chunk_and_is_recorded(env):
    env.ing.index("reference")
    key = "service-pricing-and-margins_txt_000"
    assert env.idx.docs[key]["access_scope"] == "manager"
    orig = env.ing.override_scope(key, "consultant")
    assert orig == "manager" and env.idx.docs[key]["access_scope"] == "consultant"
    others = [d for k, d in env.idx.docs.items() if k != key and d["source_id"] == "partner-price-negotiation-notes.txt"]
    assert all(d["access_scope"] == "manager" for d in others)
    m = env.ing.manifest(write=False)
    assert m["overridden_chunks"] == [key] and len(compare_with_categories(m, env.ing.docs)) == 1
    env.ing.index("reference")                                    # re-indexing restores the state
    assert env.idx.docs[key]["access_scope"] == "manager" and C.read_overrides.__name__
    assert C.read_json(env.state / "overrides.json", None) == []
