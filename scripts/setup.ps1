# Create the backend virtual environment and install all dependencies.
$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

Write-Host "[setup] repository: $Root"
python -m venv backend/.venv

$VenvPython = Join-Path $Root "backend/.venv/Scripts/python.exe"
& $VenvPython -m pip install --upgrade pip
& $VenvPython -m pip install -r backend/requirements.txt -r requirements-dev.txt

Write-Host "[setup] installing frontend packages"
Set-Location (Join-Path $Root "frontend")
npm install --no-audit --no-fund

Write-Host "[setup] done"
Write-Host "[setup] backend: $VenvPython -m uvicorn backend.app.main:app --port 8000"
Write-Host "[setup] frontend: cd frontend; npm run dev"