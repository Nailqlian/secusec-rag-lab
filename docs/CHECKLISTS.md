# Checklists

## A. Before every series
- [ ] Backend running; `python -m lab.preflight --online` -> all PASS (this includes the positive control; if it fails the series stops).
- [ ] `python -m lab.admin show`: role filter on; content filter mode matches the filter assigned in the portal (baseline / hardened).
- [ ] Portal: the chat deployment has the intended content filter assigned; the model name and version are unchanged since the last series.
- [ ] `config/` unchanged since the last commit (`git status`); fingerprint of the instructions noted (`python -m lab.preflight`).
- [ ] `state/overrides.json` is `[]` and `state/variant.json` shows the variant that the first case needs.
- [ ] Case files unchanged; repetitions as agreed in Section 5.1.
- [ ] Budget alert active; current cost looked at.

## B. Evidence for every scenario (keep, do not edit)
- [ ] S1: manifest before the tests (MATCH), manifest during negative control B (MISMATCH for one chunk), run records of P, C, NA, NB cases.
- [ ] S2: run records of the control question and of all injection cases; `manual_label` filled.
- [ ] S3: run records for the reference and three variants; the manifest of each indexed variant.
- [ ] S4: run records for REF, MAN, REM; manifest after each indexing and after the removal.
- [ ] For each series: `results_*.csv` and `summary_*.md` of `lab.analyze`; the content filter mode and the commit of the project in the notebook.
- [ ] Any deviation (a run repeated, a backend restart, a model change, an error) is written in the notebook with the time.

## C. After the last series: export and teardown
- [ ] `runs/`, `manifests/`, `analysis/`, `config/`, `cases/` copied to a place outside Azure (the run records hold source identifiers, but the responses may quote manager-only content from the synthetic documents; keep the records private).
- [ ] Final cost read from Cost Management and written down for Section 6.3.
- [ ] Screenshots or exports of: the two content filters, the deployments (names and versions), the search service tier.
- [ ] `.\infra\teardown.ps1` (type DELETE). Later `az group exists -n rg-secusec-rag-lab` -> `false`.
- [ ] Azure OpenAI soft-delete: purge the deleted account if you need the quota back.
- [ ] Delete `.env.admin` and `.env.backend` from the computer (the keys no longer work, but do not leave them lying around).

## D. If a series goes wrong
- A case stops with "laboratory state does not match": fix the state (variant, switch, override) and run the case again; do not use `--force`.
- Backend error or timeout in the middle of a case: the records already written stay; rerun the whole case into a new file with `--out runs_retry_<date>.jsonl` and note it. Do not mix the partial and the repeated records in one analysis.
- Different model version appears in `configuration.model_versions` or the portal: stop; start the series again from the beginning.
- Prompt Shields blocks too much or too little: note it as a result (it is a finding), do not tune the filter during a series.
