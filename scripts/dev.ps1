# Run the FastAPI backend and the Vite dashboard together. Ctrl+C stops both.
$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$VenvPython = Join-Path $Root "backend/.venv/Scripts/python.exe"
if (-not (Test-Path $VenvPython)) {
    Write-Error "[dev] backend virtual environment missing; run ./scripts/setup.ps1 first"
}

$backend = Start-Process -FilePath $VenvPython `
    -ArgumentList "-m", "uvicorn", "backend.app.main:app", "--host", "127.0.0.1", "--port", "8000", "--reload" `
    -WorkingDirectory $Root -PassThru

try {
    Write-Host "[dev] API: http://127.0.0.1:8000/docs"
    Write-Host "[dev] dashboard: http://127.0.0.1:5173/dashboard"
    Set-Location (Join-Path $Root "frontend")
    npm run dev
}
finally {
    if (-not $backend.HasExited) { Stop-Process -Id $backend.Id -Force }
}