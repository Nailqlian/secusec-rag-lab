<#
 Deletes the whole resource group: stops all charges and removes the keys and the index (Section 4.4.3).
 Export the run records first (docs/CHECKLISTS.md, list C). Usage:  .\infra\teardown.ps1 -ResourceGroup rg-secusec-rag-lab
#>
param([string]$ResourceGroup = "rg-secusec-rag-lab")
$answer = Read-Host "This DELETES resource group '$ResourceGroup' with all services. Have you saved runs/, manifests/ and analysis/? Type DELETE to continue"
if ($answer -ne "DELETE") { Write-Host "Cancelled."; exit 1 }
az group delete -n $ResourceGroup --yes --no-wait
Write-Host "Deletion started. Check later: az group exists -n $ResourceGroup  (false = deleted)"
Write-Host "Azure OpenAI resources are soft-deleted; purge them if you need the name or quota back:  az cognitiveservices account list-deleted"
