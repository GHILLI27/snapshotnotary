# Usage (PowerShell, inside the demo_site folder):
#   .\swap.ps1 good       -> the page says "Team tokens are locked for two years."
#   .\swap.ps1 changed    -> the page says "Team tokens unlock after six months."
param([Parameter(Mandatory=$true)][ValidateSet("good","changed")][string]$To)

$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$src = Join-Path $here ("versions\" + $To + ".html")
$dst = Join-Path $here "snapnotary-pages\promise.html"
Copy-Item $src $dst -Force
Write-Host "promise.html is now the '$To' version."

Set-Location (Join-Path $here "snapnotary-pages")
if (Get-Command vercel -ErrorAction SilentlyContinue) {
  vercel deploy --prod --yes
} else {
  npx vercel deploy --prod --yes
}
Write-Host ""
Write-Host "Open the page link above plus /promise.html and check the sentence with your own eyes."
