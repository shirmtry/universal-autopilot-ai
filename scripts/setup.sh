#!/usr/bin/env bash
# Create the backend virtual environment and install all dependencies.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

PYTHON_BIN="${PYTHON:-python}"

echo "[setup] repository: $ROOT"
"$PYTHON_BIN" -m venv backend/.venv

if [[ -x backend/.venv/Scripts/python.exe ]]; then
  VENV_PY="backend/.venv/Scripts/python.exe"
else
  VENV_PY="backend/.venv/bin/python"
fi

"$VENV_PY" -m pip install --upgrade pip
"$VENV_PY" -m pip install -r backend/requirements.txt -r requirements-dev.txt

echo "[setup] installing frontend packages"
cd frontend
npm install --no-audit --no-fund

echo "[setup] done"
echo "[setup] backend: $VENV_PY -m uvicorn backend.app.main:app --port 8000"
echo "[setup] frontend: cd frontend && npm run dev"