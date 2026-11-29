"""Shared pytest fixtures.

Every test run uses isolated temporary SQLite and report directories so the
developer database and generated evidence stay untouched.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


@pytest.fixture()
def app_client(tmp_path, monkeypatch):
    monkeypatch.setenv("UAA_DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setenv("UAA_REPORTS_DIR", str(tmp_path / "reports"))
    monkeypatch.setenv("UAA_ENABLE_CARLA_PROBE", "false")
    monkeypatch.setenv("UAA_LOG_LEVEL", "WARNING")
    monkeypatch.setenv("UAA_ENV", "test")

    from fastapi.testclient import TestClient

    from backend.app.main import create_app

    app = create_app()
    with TestClient(app) as client:
        yield client, app, tmp_path
