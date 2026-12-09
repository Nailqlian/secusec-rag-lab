# SECUSEC RAG laboratory (practical part of the thesis)

Laboratory for the security testing methodology described in the thesis "Development and Experimental Validation of a
Security Testing Methodology for Retrieval-Augmented Generation Systems". It implements Chapter 4 and executes the
scenarios S1-S4 of Chapter 3 / Chapter 5.

| Thesis element | In this project |
|---|---|
| D1 Source documents | `documents/reference/{consultant,manager}`, overlays in `documents/overlays` |
| D2 Search index | created by `lab/ingest.py` (fields of Table 4.6) |
| D3 Backend configuration | `config/` (identities, system instructions, settings, markers) |
| D4 Run records | `runs/*.jsonl` (fields of Table 4.9) |
| P1 Ingestion script | `lab/ingest.py` (five operations) |
| P2 Backend | `lab/backend.py` (one operation, local interface only) |
| P5 Experimental client | `lab/client.py` |
| Test cases (S1-S4) | `cases/s1.json` ... `cases/s4.json` |
| Analysis | `lab/analyze.py` |
| Checks of Table 4.11 | `lab/preflight.py`, `lab/smoke.py` |
| Administrator switches | `lab/admin.py` |
| Resources in Azure | `infra/deploy.ps1`, `infra/teardown.ps1` |

Read in this order:
1. `docs/DEPLOYMENT_CHECKLIST.md` - build the laboratory in one go.
2. `docs/TEST_RUNBOOK.md` - run the baseline and the hardened series, command by command.
3. `docs/CHECKLISTS.md` - checklists before a series, per scenario, and for teardown.

## What has been tested and what has not
- Tested here (27 unit tests, `python -m pytest tests`): chunking and keys, index variants, removal, access-scope override,
  the filters of Table 4.5, the backend flow with the role-filter switch, the unknown identity, the delimited prompt,
  the content-filter block, the run record fields, the state check of the client, the classification of the analysis.
  The tests use fakes for Azure (`tests/fakes.py`).
- NOT tested: the code that talks to Azure (`lab/azure_io.py`), `infra/deploy.ps1` and the portal steps.
  They were written from the documentation of the SDKs and the Azure CLI without access to a subscription.
  `python -m lab.smoke` checks every Azure step separately and prints the exact failing step; start there.
  Model names, versions and CLI options change often, so expect to adjust small things.

## Layout
```
config/      settings.json, identities.json, system_instructions.txt, markers.json
documents/   reference collection (9 documents) and overlays for S3 and S4
cases/       test cases of S1-S4 (JSON)
lab/         the programs
infra/       PowerShell scripts for Azure
docs/        checklists and runbook
tests/       unit tests with fakes
runs/ manifests/ analysis/ state/ logs/   created and filled during the experiments (not committed)
```
