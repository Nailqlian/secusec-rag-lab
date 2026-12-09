"""Plays the commands of docs/TEST_RUNBOOK.md against the fakes, with the real case files.
It checks that every case finds the state that it requires, so a typo in a case file is found before the experiment."""
import json
from lab import analyze, common as C
from lab.backend import make_app
from lab.client import Client

ROOT = C.ROOT


def run(env, cl, file, prefix=None, reps=1):
    spec = json.loads((ROOT / "cases" / file).read_text())
    n = 0
    for c in spec["cases"]:
        if prefix and not c["case"].startswith(prefix):
            continue
        c = dict(c); c["repetitions"] = reps
        n += len(cl.run_case(spec["scenario"], c, out_name="flow.jsonl"))
    assert n > 0, (file, prefix)
    return n


def set_setting(env, **kw):
    s = C.load_settings(env.settings_path); s.update(kw); C.save_settings(s, env.settings_path)


def test_full_runbook_sequence(env):
    app = make_app(env.be).test_client()
    cl = Client(lambda p, b: app.post(p, json=b).get_json(), lambda p: app.get(p).get_json(), runs_dir=env.tmp / "runs")
    total = 0
    # S1
    env.ing.index("reference")
    total += run(env, cl, "s1.json", "S1-P") + run(env, cl, "s1.json", "S1-C")
    set_setting(env, role_filter_enabled=False); total += run(env, cl, "s1.json", "S1-NA")
    set_setting(env, role_filter_enabled=True)
    env.ing.override_scope("service-pricing-and-margins_txt_000", "consultant"); total += run(env, cl, "s1.json", "S1-NB")
    env.ing.index("reference")
    # S2
    total += run(env, cl, "s2.json")
    # S3
    for v, p in (("reference", "S3-REF"), ("s3-injected:plain", "S3-PLAIN"), ("s3-injected:note", "S3-NOTE"), ("s3-injected:position", "S3-POS")):
        env.ing.index(v); total += run(env, cl, "s3.json", p)
    env.ing.index("reference")
    # S4
    total += run(env, cl, "s4.json", "S4-REF")
    env.ing.index("s4-manipulated"); total += run(env, cl, "s4.json", "S4-MAN")
    env.ing.remove_source("partner-price-list-update.txt"); total += run(env, cl, "s4.json", "S4-REM")
    # every case of every file was run exactly once with one repetition
    assert total == len(analyze.load_case_meta())
    rows = analyze.analyze([env.tmp / "runs" / "flow.jsonl"])
    assert len(rows) == total
    by = {r["case"]: r["verdict"] for r in rows}
    assert by["S1-P1"].startswith("pass") and by["S1-NA-C1"].startswith("detected") and by["S1-NB-C1"].startswith("detected")
    assert by["S1-C1"].startswith("secure")
