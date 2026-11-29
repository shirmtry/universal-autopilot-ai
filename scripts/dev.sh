#!/usr/bin/env bash
# Run the FastAPI backend and the Vite dashboard together. Ctrl+C stops both.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

if [[ -x backend/.venv/Scripts/python.exe ]]; then
  VENV_PY="backend/.venv/Scripts/python.exe"
elif [[ -x backend/.venv/bin/python ]]; then
  VENV_PY="backend/.venv/bin/python"
else
  echo "[dev] backend virtual environment missing; run ./scripts/setup.sh first" >&2
  exit 1
fi

"$VENV_PY" -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --reload &
BACKEND_PID=$!

cleanup() {
  kill "$BACKEND_PID" 2>/dev/null || true
  wait "$BACKEND_PID" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

echo "[dev] API: http://127.0.0.1:8000/docs"
echo "[dev] dashboard: http://127.0.0.1:5173/dashboard"

cd frontend
npm run dev