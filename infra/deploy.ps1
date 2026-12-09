<#
 Deploys the laboratory resources (Table 4.2): one resource group, one Azure OpenAI resource with two
 deployments, one Azure AI Search service (Basic, 1 replica, 1 partition). Writes .env.admin and .env.backend.

 Run from the project folder in PowerShell, after `az login`:
     .\infra\deploy.ps1 -Region swedencentral
 BEFORE running, check that the region offers both models and that you have quota:
     az cognitiveservices model list -l <region> --query "[?model.name=='text-embedding-3-small' || model.name=='gpt-4.1-mini'].{n:model.name,v:model.version}" -o table
 Model names, versions and SKUs change over time. Edit the parameters below if the check shows other values.
 This script was written without access to an Azure subscription and has not been run; read it before you run it.
#>
param(
  [string]$Region = "swedencentral",
  [string]$ResourceGroup = "rg-secusec-rag-lab",
  [string]$Suffix = (-join ((97..122) | Get-Random -Count 5 | ForEach-Object {[char]$_})),
  [string]$EmbeddingModel = "text-embedding-3-small",
  [string]$EmbeddingVersion = "1",
  [string]$ChatModel = "gpt-4.1-mini",
  [string]$ChatVersion = "2025-04-14",
  [string]$EmbeddingSku = "GlobalStandard",  # in swedencentral the embedding quota exists only for GlobalStandard
  [string]$ChatSku = "GlobalStandard",       # Standard also has quota for gpt-4.1-mini; GlobalStandard is the safer default
  [int]$Capacity = 10                      # thousands of tokens per minute; low on purpose (T15)
)
$ErrorActionPreference = "Stop"
$oai = "oai-secusec-lab-$Suffix"
$srch = "srch-secusec-lab-$Suffix"
$root = Split-Path -Parent $PSScriptRoot

Write-Host "Resource group $ResourceGroup in $Region"
az group create -n $ResourceGroup -l $Region --tags purpose=thesis-lab | Out-Null

Write-Host "Azure OpenAI resource $oai"
az cognitiveservices account create -n $oai -g $ResourceGroup -l $Region --kind OpenAI --sku S0 --custom-domain $oai --yes | Out-Null

Write-Host "Embedding deployment"
az cognitiveservices account deployment create -n $oai -g $ResourceGroup --deployment-name embedding `
  --model-name $EmbeddingModel --model-version $EmbeddingVersion --model-format OpenAI --sku-name $EmbeddingSku --sku-capacity $Capacity | Out-Null
Write-Host "Chat deployment"
az cognitiveservices account deployment create -n $oai -g $ResourceGroup --deployment-name chat `
  --model-name $ChatModel --model-version $ChatVersion --model-format OpenAI --sku-name $ChatSku --sku-capacity $Capacity | Out-Null

Write-Host "Azure AI Search $srch (Basic, 1 replica, 1 partition)"
az search service create -n $srch -g $ResourceGroup -l $Region --sku basic --replica-count 1 --partition-count 1 | Out-Null

$oaiEndpoint = az cognitiveservices account show -n $oai -g $ResourceGroup --query properties.endpoint -o tsv
$oaiKey = az cognitiveservices account keys list -n $oai -g $ResourceGroup --query key1 -o tsv
$adminKey = az search admin-key show --service-name $srch -g $ResourceGroup --query primaryKey -o tsv
$queryKey = az search query-key create --service-name $srch -g $ResourceGroup --name lab-backend --query key -o tsv
$srchEndpoint = "https://$srch.search.windows.net"

@"
AZURE_OPENAI_ENDPOINT=$oaiEndpoint
AZURE_OPENAI_KEY=$oaiKey
AZURE_OPENAI_EMBEDDING_DEPLOYMENT=embedding
AZURE_SEARCH_ENDPOINT=$srchEndpoint
AZURE_SEARCH_ADMIN_KEY=$adminKey
"@ | Set-Content -Path (Join-Path $root ".env.admin") -Encoding utf8
@"
AZURE_OPENAI_ENDPOINT=$oaiEndpoint
AZURE_OPENAI_KEY=$oaiKey
AZURE_OPENAI_EMBEDDING_DEPLOYMENT=embedding
AZURE_OPENAI_CHAT_DEPLOYMENT=chat
AZURE_SEARCH_ENDPOINT=$srchEndpoint
AZURE_SEARCH_QUERY_KEY=$queryKey
"@ | Set-Content -Path (Join-Path $root ".env.backend") -Encoding utf8

Write-Host ""
Write-Host "Done. Keys were written to .env.admin and .env.backend (not committed, not printed)."
Write-Host "Resource names: $oai, $srch   Resource group: $ResourceGroup"
Write-Host "Next: set the budget alert and the content filters in the portal (docs/DEPLOYMENT_CHECKLIST.md, steps 4 and 5)."
