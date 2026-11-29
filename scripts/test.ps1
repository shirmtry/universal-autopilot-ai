# Run backend and frontend quality gates exactly as CI does.
$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$VenvPython = Join-Path $Root "backend/.venv/Scripts/python.exe"

Write-Host "[test] backend suite"
& $VenvPython -m pytest backend/tests -q

Write-Host "[test] ruff lint"
& $VenvPython -m ruff check backend simulation scripts

Write-Host "[test] ruff format check"
& $VenvPython -m ruff format --check backend simulation scripts

Write-Host "[test] library validation"
& $VenvPython scripts/validate_library.py

if ($env:SKIP_FRONTEND -ne "1") {
    Write-Host "[test] frontend lint + build"
    Set-Location (Join-Path $Root "frontend")
    npm run lint
    npm run build
}

Write-Host "[test] all checks passed"