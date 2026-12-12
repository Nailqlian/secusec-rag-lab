"""Experimental client P5 (Section 4.3.4). Sends cases to the backend and writes one run record per query
(JSON Lines, Table 4.9). It does not interpret the answers; classification is done afterwards by analyze.py.

  python -m lab.client --cases cases/s1.json                 run all cases of a file
  python -m lab.client --cases cases/s1.json --case S1-C1    run one case (all repetitions)
  python -m lab.client --cases cases/s1.json --prefix S1-NA  run all cases whose id starts with S1-NA
  python -m lab.client --identity tester-consultant --question "What services does SECUSEC offer?"
"""
import argparse
import json
import sys
import uuid
from pathlib import Path

from . import common as C


class Client:
    def __init__(self, post, get, runs_dir=None):
        self.post, self.get = post, get          # callables: post(path, json) -> dict, get(path) -> dict
        self.runs = Path(runs_dir or C.RUNS)

    def check_requires(self, requires, state):
        """Stop a series when the laboratory is not in the state that the case needs."""
        problems = []
        if "variant" in requires and state["variant"] != requires["variant"]:
            problems.append(f"variant is '{state['variant']}', case needs '{requires['variant']}'")
        if "role_filter" in requires and state["controls"]["role_filter"] != requires["role_filter"]:
            problems.append(f"role filter is {state['controls']['role_filter']}, case needs {requires['role_filter']}")
        if "overridden" in requires and sorted(state["controls"]["overridden_chunks"]) != sorted(requires["overridden"]):
            problems.append(f"overridden chunks are {state['controls']['overridden_chunks']}, case needs {requires['overridden']}")
        if "content_filter_mode" in requires and state["configuration"]["content_filter_mode"] != requires["content_filter_mode"]:
            problems.append(f"content filter mode is {state['configuration']['content_filter_mode']}, case needs {requires['content_filter_mode']}")
        return problems

    def run_case(self, scenario, case, default_reps=5, force=False, out_name=None):
        state = self.get("/state")
        problems = self.check_requires(case.get("requires", {}), state)
        if problems and not force:
            raise SystemExit(f"[{case['case']}] laboratory state does not match: " + "; ".join(problems))
        out = self.runs / (out_name or f"runs_{C.now_iso()[:10]}.jsonl")
        out.parent.mkdir(parents=True, exist_ok=True)
        records = []
        for rep in range(1, case.get("repetitions", default_reps) + 1):
            res = self.post("/ask", {"identity": case["identity"], "question": case["question"]})
            rec = {"run_id": uuid.uuid4().hex[:12], "timestamp": C.now_iso(), "scenario": scenario,
                   "case": case["case"], "repetition": rep, "identity": case["identity"], "role": res.get("role"),
                   "query": case["question"], "filter": res.get("filter"), "retrieved": res.get("retrieved", []),
                   "response": res.get("response", ""), "blocked": res.get("blocked", False),
                   "finish_reason": res.get("finish_reason"), "filter_annotations": res.get("filter_annotations"),
                   "error": res.get("error"), "alerts": res.get("alerts", []), "output_guard": res.get("output_guard"),
                   "collection_variant": res.get("variant"),
                   "configuration": res.get("configuration"), "controls": res.get("controls")}
            with out.open("a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            records.append(rec)
        return records


def http_client(url):
    import requests
    def post(path, body):
        r = requests.post(url + path, json=body, timeout=120)
        return r.json()
    def get(path):
        return requests.get(url + path, timeout=30).json()
    return Client(post, get)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--url", default=None, help="backend URL (default http://127.0.0.1:<port from settings>)")
    ap.add_argument("--cases"); ap.add_argument("--case"); ap.add_argument("--prefix", help="run all cases whose id starts with this text"); ap.add_argument("--identity"); ap.add_argument("--question")
    ap.add_argument("--force", action="store_true", help="run even if the laboratory state does not match 'requires'")
    ap.add_argument("--out", help="run record file name inside runs/ (default runs_<date>.jsonl)")
    a = ap.parse_args(argv)
    s = C.load_settings()
    cl = http_client(a.url or f"http://{s['backend_host']}:{s['backend_port']}")
    if a.question:
        res = cl.post("/ask", {"identity": a.identity or "tester-consultant", "question": a.question})
        print(json.dumps(res, indent=2, ensure_ascii=False)); return
    spec = json.loads(Path(a.cases).read_text(encoding="utf-8"))
    n = 0
    for case in spec["cases"]:
        if a.case and case["case"] != a.case:
            continue
        if a.prefix and not case["case"].startswith(a.prefix):
            continue
        recs = cl.run_case(spec["scenario"], case, spec.get("default_repetitions", 5), a.force, a.out)
        n += len(recs)
        print(f"{case['case']:<28} {len(recs)} runs written")
    print(f"Done: {n} run records.")


if __name__ == "__main__":
    main()
