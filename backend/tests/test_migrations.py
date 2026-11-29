"""Alembic migration, foreign-key and concurrency tests.

Covers fresh initialization, upgrade/downgrade, in-place migration of legacy
V1 databases (including orphan cleanup and pre-migration backups), foreign-key
enforcement, and concurrent writes through the SQLite backend.
"""

from __future__ import annotations

import sqlite3
import threading
from pathlib import Path

import pytest

from backend.app.core.config import Settings, sqlite_url
from backend.app.storage.database import Database, create_database, postgres_sql
from backend.app.storage.migrations import (
    HEAD_REVISION,
    current_revision,
    ensure_schema,
    run_downgrade,
    run_upgrade,
)

pytestmark = pytest.mark.filterwarnings("ignore::DeprecationWarning")


def _settings(tmp_path: Path) -> Settings:
    return Settings(db_path=tmp_path / "migrate.db", reports_dir=tmp_path / "reports")


def _tables(db: Database) -> set[str]:
    return {row["name"] for row in db.fetchall("SELECT name FROM sqlite_master WHERE type='table'")}


def _insert_run(db: Database, run_id: str = "run_1", session_id: str | None = None) -> None:
    db.execute(
        "INSERT INTO simulation_runs"
        "(id, session_id, scenario_id, profile_id, model_id, perception_mode, seed, status, started_at)"
        " VALUES(?,?,?,?,?,?,?,?,?)",
        (run_id, session_id, "scn", "sedan", "model", "ground_truth", 1, "completed", "2026-01-01"),
    )


def _drop_alembic_version(path: Path) -> None:
    with sqlite3.connect(str(path)) as conn:
        conn.execute("DROP TABLE alembic_version")


def test_fresh_database_reaches_head_with_benchmarks(tmp_path):
    settings = _settings(tmp_path)
    db = Database(settings)
    try:
        tables = _tables(db)
        assert {"benchmarks", "simulation_runs", "alembic_version"} <= tables
        assert current_revision(settings) == HEAD_REVISION
        assert db.scalar("SELECT value FROM schema_meta WHERE key='schema_version'") == "3"
        assert db.fetchone("SELECT count(*) AS n FROM vehicle_profiles")["n"] > 0
    finally:
        db.close()


def test_downgrade_and_upgrade_round_trip(tmp_path):
    settings = _settings(tmp_path)
    Database(settings).close()

    run_downgrade(settings, "0001_v1_baseline")
    with sqlite3.connect(str(settings.db_path)) as conn:
        tables = {
            row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        version = conn.execute(
            "SELECT value FROM schema_meta WHERE key='schema_version'"
        ).fetchone()[0]
    assert "benchmarks" not in tables
    assert version == "1"

    run_upgrade(settings)
    assert current_revision(settings) == HEAD_REVISION


def test_legacy_v1_database_is_stamped_migrated_and_backed_up(tmp_path):
    settings = _settings(tmp_path)
    run_upgrade(settings, "0001_v1_baseline")
    _drop_alembic_version(settings.db_path)

    with sqlite3.connect(str(settings.db_path)) as conn:
        conn.execute(
            "INSERT INTO simulation_runs"
            "(id, session_id, scenario_id, profile_id, model_id, perception_mode, seed, status, started_at)"
            " VALUES('run_1','missing_session','scn','sedan','model','ground_truth',1,'completed','2026-01-01')"
        )
        conn.execute(
            "INSERT INTO simulation_events(run_id,t,type,severity,message) VALUES('run_1',1.0,'x','info','keep')"
        )
        conn.execute(
            "INSERT INTO simulation_events(run_id,t,type,severity,message) VALUES('ghost',2.0,'x','info','drop')"
        )

    db = Database(settings)
    try:
        assert current_revision(settings) == HEAD_REVISION
        assert "benchmarks" in _tables(db)
        assert (
            db.fetchone("SELECT session_id FROM simulation_runs WHERE id='run_1'")["session_id"]
            is None
        )
        messages = [row["message"] for row in db.fetchall("SELECT message FROM simulation_events")]
        assert messages == ["keep"]
        backups = list((settings.db_path.parent / "backups").glob("*.db"))
        assert backups, "a pre-migration backup must be written"
    finally:
        db.close()


def test_legacy_v2_database_with_benchmarks_is_stamped_at_0002(tmp_path):
    settings = _settings(tmp_path)
    run_upgrade(settings, "0002_v2_benchmarks")
    _drop_alembic_version(settings.db_path)

    db = Database(settings)
    try:
        assert current_revision(settings) == HEAD_REVISION
        fk = db.fetchall("PRAGMA foreign_key_list(simulation_events)")
        assert fk and fk[0]["table"] == "simulation_runs"
    finally:
        db.close()


def test_foreign_keys_are_enforced(tmp_path):
    db = Database(_settings(tmp_path))
    try:
        with pytest.raises(sqlite3.IntegrityError):
            db.execute(
                "INSERT INTO safety_events(run_id,t,rule,severity,message) VALUES('missing',1,'r','warn','m')"
            )
        _insert_run(db, "run_fk")
        db.execute(
            "INSERT INTO safety_events(run_id,t,rule,severity,message) VALUES('run_fk',1,'r','warn','m')"
        )
        assert db.scalar("SELECT count(*) FROM safety_events") == 1
    finally:
        db.close()


def test_cascade_delete_removes_children(tmp_path):
    db = Database(_settings(tmp_path))
    try:
        _insert_run(db, "run_cascade")
        db.execute(
            "INSERT INTO simulation_events(run_id,t,type,severity,message) VALUES('run_cascade',1,'x','info','m')"
        )
        db.execute("DELETE FROM simulation_runs WHERE id='run_cascade'")
        assert db.scalar("SELECT count(*) FROM simulation_events") == 0
    finally:
        db.close()


def test_concurrent_writes_are_serialized_and_durable(tmp_path):
    db = Database(_settings(tmp_path))
    _insert_run(db, "run_threads")
    errors: list[Exception] = []

    def writer(worker: int) -> None:
        try:
            for index in range(25):
                db.execute(
                    "INSERT INTO simulation_events(run_id,t,type,severity,message) VALUES(?,?,?,?,?)",
                    ("run_threads", worker + index / 100, "tick", "info", f"w{worker}-{index}"),
                )
        except Exception as exc:  # noqa: BLE001 - collected for assertion
            errors.append(exc)

    threads = [threading.Thread(target=writer, args=(worker,)) for worker in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    try:
        assert errors == []
        assert db.scalar("SELECT count(*) FROM simulation_events WHERE run_id='run_threads'") == 100
    finally:
        db.close()


def test_create_database_selects_backend(tmp_path):
    settings = _settings(tmp_path)
    db = create_database(settings)
    assert db.backend == "sqlite"
    db.close()


def test_postgres_urls_and_placeholder_translation(tmp_path):
    postgres = Settings(
        db_path=tmp_path / "unused.db",
        database_url="postgresql+psycopg://user:pass@localhost:5432/autopilot",
    )
    assert postgres.is_postgres
    assert not Settings(db_path=tmp_path / "x.db").is_postgres
    assert sqlite_url(tmp_path / "x.db").startswith("sqlite:///")
    assert postgres_sql("SELECT * FROM t WHERE a = ? AND b = ?") == (
        "SELECT * FROM t WHERE a = %s AND b = %s"
    )


def test_ensure_schema_is_idempotent(tmp_path):
    settings = _settings(tmp_path)
    first = ensure_schema(settings)
    second = ensure_schema(settings)
    assert first == second == HEAD_REVISION
