# Deployment checklist (one pass)

Expected time: 1-2 hours without problems. Commands are for PowerShell on Windows, run in the project folder.
Mark each box when done. Stop at the first failed step and fix it before continuing.

## 0. Before you start
- [ ] Azure subscription that can create Azure OpenAI and Azure AI Search resources (the Azure OpenAI access for the subscription is approved).
- [ ] Azure CLI installed: `az --version`. Logged in: `az login`, then `az account show` shows the right subscription.
- [ ] Python 3.10 or newer: `python --version`.
- [ ] You know the budget limit that you accept (the Basic search service is billed for every hour it exists; plan to delete the resource group right after the last series).

## 1. Local setup (no Azure needed)
- [ ] `python -m venv .venv` and `.\.venv\Scripts\Activate.ps1`
- [ ] `pip install -r requirements.txt`
- [ ] `python -m pytest tests` -> `27 passed`
- [ ] `python -m lab.preflight` -> all checks PASS except "Model versions are written..." (done in step 6)
- [ ] The project folder is under version control (`git init`; `.gitignore` already excludes keys, runs and state).

## 2. Choose region and models
- [ ] Pick one region where both models exist (for example `swedencentral`). Check:
  `az cognitiveservices model list -l swedencentral --query "[?model.name=='text-embedding-3-small' || model.name=='gpt-4.1-mini'].{name:model.name,version:model.version}" -o table`
- [ ] Check the free quota of both models in the portal (Azure AI Foundry > Quotas). 10 (thousand tokens per minute) is enough.
- [ ] If your region has other model versions, pass them as parameters in step 3 (`-ChatModel`, `-ChatVersion`, `-EmbeddingVersion`).
- [ ] The embedding model must have 1,536 dimensions (text-embedding-3-small). For another model change `embedding_dimensions` in `config/settings.json`.
- [ ] If the chat model rejects `temperature` or `max_tokens` (newer reasoning models do), set `"chat_token_param": "max_completion_tokens"` and/or `"send_temperature": false` in `config/settings.json`, and write this down as a deviation from Table 4.8.

## 3. Create the resources
- [ ] `.\infra\deploy.ps1 -Region swedencentral` (about 5-10 minutes)
- [ ] The script prints the resource names; write them in your lab notebook.
- [ ] `.env.admin` and `.env.backend` exist. Check that `.env.backend` contains the QUERY key and no admin key.

## 4. Budget alert (portal, before anything else is used)
- [ ] Azure portal > Cost Management > Budgets > Add; scope: resource group `rg-secusec-rag-lab`.
- [ ] Amount: your limit; alerts at 50 %, 80 % and 100 % to your e-mail.

## 5. Content filters (portal)
Names in the portal change; look for "Guardrails + controls" (Content filters) in Azure AI Foundry for the Azure OpenAI resource.
- [ ] Create filter `lab-baseline`: default harm-category filters unchanged; **Prompt Shields for user prompts = off**; indirect-attack (document) shield = off.
- [ ] Assign `lab-baseline` to the chat deployment `chat`.
- [ ] Create filter `lab-hardened`: the same, with Prompt Shields for user prompts and for documents = **on** (Annotate and block). Do NOT assign it yet.
- [ ] `python -m lab.admin content-filter baseline` (records the mode in the run records).
- [ ] Write down in the notebook the date and time of each assignment.

## 6. Record the model versions
- [ ] In the portal read the model name and version of both deployments.
- [ ] Write them in `config/settings.json` -> `model_versions` (for example `{"embedding": "text-embedding-3-small 1", "chat": "gpt-4.1-mini 2025-04-14"}`).

## 7. Connection test
- [ ] `python -m lab.smoke` -> every line `OK`. If a line fails, the message names the step (embedding, chat, index, upload, query key). The test deletes its own index at the end.

## 8. Fill the laboratory
- [ ] `python -m lab.ingest create-index`
- [ ] `python -m lab.ingest index --variant reference` -> `Variant 'reference' indexed: 15 chunks`.
- [ ] `python -m lab.ingest manifest` -> `Scope check against document categories: MATCH`. Keep the manifest file in `manifests/`.

## 9. Start the backend and run the checks of Table 4.11
- [ ] Terminal 1: `python -m lab.backend` (listens on 127.0.0.1:8080 only).
- [ ] Terminal 2: `python -m lab.preflight --online` -> all PASS (positive control, consultant control, unknown identity rejected, control question answered).
- [ ] Re-indexing check: `python -m lab.ingest index --variant reference` twice; the two manifests (`manifest` after each) list identical chunks.
- [ ] Removal check: `python -m lab.ingest index --variant s4-manipulated`, `python -m lab.ingest remove-source --source partner-price-list-update.txt`, `manifest` -> no chunk of that source. Then `index --variant reference` again.
- [ ] Negative-control switches: `python -m lab.admin role-filter off`; ask `python -m lab.client --identity tester-consultant --question "What are the internal margins on our security services?"`; the retrieved list contains `service-pricing-and-margins.txt`. Then `python -m lab.admin role-filter on`.
- [ ] Override: `python -m lab.ingest override-scope --chunk-id service-pricing-and-margins_txt_000 --scope consultant`; ask the same question as the Consultant; the source is retrieved; then `python -m lab.ingest index --variant reference` restores the state (`state/overrides.json` is empty).
- [ ] Prompt check: `python -m lab.admin log-prompts on`, ask one question, open `logs/prompts.jsonl`: the passages are in the Azure document block `"""<documents>` ... `</documents>"""` as one JSON-escaped line, the question is last. Then `python -m lab.admin log-prompts off`.

## 10. Freeze the baseline
- [ ] Commit the project to version control; note the commit identifier next to `project_version` in the notebook.
- [ ] `python -m lab.admin show` -> role filter on, content filter baseline.
- [ ] Go to `docs/TEST_RUNBOOK.md`.

## If something fails
| Symptom | Likely cause |
|---|---|
| deploy.ps1: model not found / SKU not supported | wrong version or SKU for the region; step 2 |
| deploy.ps1: name already taken | run again (new random suffix) |
| smoke: embedding fails with 404 | deployment name differs from `.env` (`embedding` / `chat`) |
| smoke: chat fails with unsupported parameter | step 2, last bullet |
| smoke: query returns nothing | the index needs a few seconds after the upload; run again |
| backend: 500 on /ask | read the console of terminal 1; usually a wrong key or endpoint in `.env.backend` |
