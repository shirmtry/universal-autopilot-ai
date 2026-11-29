#!/usr/bin/env bash
# Run backend and frontend quality gates exactly as CI does.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

if [[ -x backend/.venv/Scripts/python.exe ]]; then
  VENV_PY="backend/.venv/Scripts/python.exe"
else
  VENV_PY="backend/.venv/bin/python"
fi

echo "[test] backend suite"
"$VENV_PY" -m pytest backend/tests -q

echo "[test] ruff lint"
"$VENV_PY" -m ruff check backend simulation scripts

echo "[test] ruff format check"
"$VENV_PY" -m ruff format --check backend simulation scripts

echo "[test] library validation"
"$VENV_PY" scripts/validate_library.py

if [[ "${SKIP_FRONTEND:-0}" != "1" ]]; then
  echo "[test] frontend lint + build"
  cd frontend
  npm run lint
  npm run build
fi

echo "[test] all checks passed"