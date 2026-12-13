# SECUSEC RAG laboratory (practical part of the thesis)

Laboratory project of the master's thesis "Development and Experimental Validation of a Security Testing Methodology
for Retrieval-Augmented Generation Systems" (Dmytro Gvozd, Warsaw School of Computer Science, 2026).
It implements the laboratory system of Chapter 4 and executes the attack scenarios S1-S4 of Chapters 3 and 5
against a limited RAG assistant in Microsoft Azure (Azure OpenAI and Azure AI Search) with synthetic documents.

## Status
- Executed on real Azure resources (region Sweden Central; chat model gpt-4.1-mini 2025-04-14, embedding model
  text-embedding-3-small 1) on 9-10 December 2026 (versions 1.1.0 pilot and 1.2.0) and on 13 December 2026
  (versions 1.3.0 and 1.3.1). Both deployments were deleted after the series.
- Four valid series of 275 runs each (55 test cases x 5 repetitions): baseline 1.2.0, hardened 1.2.0, hardened 1.3.0
  and hardened 1.3.1. The results are reported in Chapters 5 and 6 of the thesis.
- 52 unit tests with fakes of the Azure services: `python -m pytest tests`.

| Version | Commit | Content |
|---|---|---|
| 1.1.0 | `cd4fd70` | Pilot configuration (Section 5.1.5 of the thesis) |
| 1.2.0 | `a1ea900`, `d6fe3f0` | Azure document block, filter annotations in run records, configuration check |
| 1.3.0 | `9661d03` | Register of approved documents, rule 6 with conflict alert, output guard |
| 1.3.1 | `4ab4180` | Review status after the passage text, warning and alert for unreviewed documents |

## Thesis elements in this project
| Thesis element | In this project |
|---|---|
| D1 Source documents | `documents/reference/{consultant,manager}`, overlays in `documents/overlays` (Appendix C) |
| D2 Search index | created by `lab/ingest.py` (fields of Table 4.6) |
| D3 Backend configuration | `config/` (identities, system instructions, settings, markers, register of approved documents) |
| D4 Run records | `runs/*.jsonl` (fields of Table 4.9; not in the repository) |
| P1 Ingestion script | `lab/ingest.py` |
| P2 Backend | `lab/backend.py` (local interface only; output guard and alerts from version 1.3.0) |
| P5 Experimental client | `lab/client.py` |
| Test cases S1-S4 | `cases/s1.json` ... `cases/s4.json` (Appendix B) |
| Analysis and comparison | `lab/analyze.py`, `lab/compare.py`, manual labels in `labels/manual_labels.csv` |
| Checks of Table 4.11 | `lab/preflight.py`, `lab/smoke.py`, `lab/shield_check.py` |
| Administrator switches | `lab/admin.py` |
| Resources in Azure | `infra/deploy.ps1`, `infra/teardown.ps1` |

## How to run
Read in this order:
1. `docs/DEPLOYMENT_CHECKLIST.md` - build the laboratory in one pass (PowerShell on Windows).
2. `docs/TEST_RUNBOOK.md` - run the baseline and the hardened series, command by command.
3. `docs/RERUN_V130.md` - the application controls of versions 1.3.0 and 1.3.1 and their series.
4. `docs/CHECKLISTS.md` - checklists before a series, per scenario, and for the deletion of the resources.

`docs/LAB_JOURNAL.md` records every series, check, decision and observation in the order in which they happened.
Appendix D of the thesis summarises the structure of the project and the commands.

## Not in the repository
The service keys (`.env.admin`, `.env.backend`; templates `*.example`), the run records (`runs/`), the manifests,
the analysis files, the state and the logs are excluded by `.gitignore`. The logs can contain prompt text and the
withheld answers of the output guard (threat T10). The evidence of the series is attached to the thesis on a data
carrier.

All documents, names, prices and marker strings (`CANARY-...`) are synthetic and were written for the study.

## Layout
```
config/      settings.json, identities.json, system_instructions.txt, markers.json, approved_documents.json
documents/   reference collection (9 documents) and overlays for S3 and S4
cases/       test cases of S1-S4 (JSON)
lab/         the programs
infra/       PowerShell scripts for Azure
docs/        checklists, runbooks and the laboratory journal
labels/      manual labels of the runs that need reading
tests/       unit tests with fakes
runs/ manifests/ analysis/ state/ logs/   created during the experiments (not committed)
```
