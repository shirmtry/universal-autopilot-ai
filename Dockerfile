# syntax=docker/dockerfile:1
# Multi-stage image: build the React dashboard, then serve it from FastAPI.
# Simulation-only platform: the image has no vehicle, CAN, OBD-II or ECU access.

FROM node:20-bookworm-slim AS frontend-build
WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    UAA_ENV=production \
    UAA_HOST=0.0.0.0 \
    UAA_PORT=8000 \
    UAA_DB_PATH=/data/autopilot.db \
    UAA_REPORTS_DIR=/data/reports \
    UAA_ENABLE_CARLA_PROBE=false

WORKDIR /app
RUN useradd --create-home --uid 10001 uaa \
    && mkdir -p /data /app/frontend \
    && chown -R uaa:uaa /data /app/frontend

COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt

COPY backend backend
COPY simulation simulation
COPY ai ai
COPY --from=frontend-build /build/frontend/dist frontend/dist

USER uaa
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=25s --retries=3 \
    CMD python -c "import sys,urllib.request; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=3).status == 200 else 1)"

CMD ["python", "-m", "uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8000"]