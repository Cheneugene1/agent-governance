# One-click Agent Governance installer (Windows PowerShell).
$ErrorActionPreference = "Stop"
$py = Get-Command python -ErrorAction SilentlyContinue
if (-not $py) {
  Write-Error "python not found - install Python 3.11+ first."
  exit 1
}
& python (Join-Path $PSScriptRoot "install.py") @args
