# Usage (PowerShell, inside D:\SnapshotNotary):
#   .\publish.ps1
# First create an EMPTY repo named snapshotnotary on https://github.com/new (account GHILLI27).
$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $here

if (-not (Test-Path ".git")) { git init -b main }
git add -A
git commit -m "Snapshot Notary: contract, website, tests and evidence" 2>$null
if (-not (git remote)) { git remote add origin https://github.com/GHILLI27/snapshotnotary.git }
git push -u origin main
Write-Host ""
Write-Host "Done. Repo: https://github.com/GHILLI27/snapshotnotary"
