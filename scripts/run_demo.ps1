$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
if (-not (Test-Path .venv)) {
  python -m venv .venv
}
& .\.venv\Scripts\Activate.ps1
pip install -q -r requirements.txt
if (-not $env:GH_EXE) {
  $gh = Get-Command gh -ErrorAction SilentlyContinue
  if ($gh) { $env:GH_EXE = $gh.Source }
}
streamlit run app.py
