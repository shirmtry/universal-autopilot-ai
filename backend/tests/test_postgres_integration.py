"""Optional PostgreSQL integration test.

Skipped unless ``UAA_TEST_POSTGRES_URL`` points at a disposable database, for
example::

    set UAA_TEST_POSTGRES_URL=postgresql://postgres:postgres@localhost:5432/uaa_test
    backend/.venv/Scripts/python.exe -m pytest backend/tests/test_postgres_integration.py

The test creates the schema through Alembic, exercises the repository contract,
checks foreign-key enforcement and removes the schema again.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from backend.app.core.config import Settings
from backend.app.storage.database import create_database
from backend.app.storage.migrations import run_downgrade

POSTGRES_URL = os.environ.get("UAA_TEST_POSTGRES_URL")

pytestmark = pytest.mark.skipif(
    not POSTGRES_URL, reason="set UAA_TEST_POSTGRES_URL to run PostgreSQL tests"
)


def test_postgres_schema_and_repository_contract(tmp_path: Path):
    import psycopg

    settings = Settings(
        db_path=tmp_path / "unused.db",
        reports_dir=tmp_path / "reports",
        database_url=POSTGRES_URL,
    )
    db = create_database(settings)
    try:
        assert db.backend == "postgresql"
        assert db.fetchone("SELECT version_num FROM alembic_version")["version_num"].startswith(
            "0003"
        )
        db.execute(
            "INSERT INTO simulation_runs"
            "(id, session_id, scenario_id, profile_id, model_id, perception_mode, seed, status, started_at)"
            " VALUES(?,?,?,?,?,?,?,?,?)",
            ("pg_run", None, "scn", "sedan", "model", "ground_truth", 1, "completed", "2026-01-01"),
        )
        db.execute(
            "INSERT INTO simulation_events(run_id,t,type,severity,message) VALUES(?,?,?,?,?)",
            ("pg_run", 1.0, "tick", "info", "hello"),
        )
        assert db.scalar("SELECT count(*) FROM simulation_events") == 1
        with pytest.raises(psycopg.errors.ForeignKeyViolation):
            db.execute(
                "INSERT INTO simulation_events(run_id,t,type,severity,message) VALUES(?,?,?,?,?)",
                ("ghost", 1.0, "tick", "info", "bad"),
            )
        db.execute("DELETE FROM simulation_runs WHERE id = ?", ("pg_run",))
        assert db.scalar("SELECT count(*) FROM simulation_events") == 0
    finally:
        db.close()
        run_downgrade(settings, "base", backup=False)
