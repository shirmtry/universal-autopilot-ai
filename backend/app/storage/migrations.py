"""Alembic-backed schema management for SQLite and PostgreSQL.

The application never issues raw ``CREATE TABLE`` statements. Every start-up
runs ``ensure_schema`` which:

1. detects existing (V1) databases that predate Alembic and stamps them at the
   matching baseline revision,
2. backs up a non-empty SQLite file before any pending schema change,
3. upgrades the database to ``head``.

This keeps fresh installations, upgraded V1 databases and PostgreSQL deployments
on a single, testable migration path.
"""

from __future__ import annotations

import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, inspect

from backend.app.core.config import REPO_ROOT, Settings

ALEMBIC_DIR = REPO_ROOT / "backend" / "migrations"
HEAD_REVISION = "0003_v2_integrity_fks"
BASELINE_REVISION = "0001_v1_baseline"


def alembic_config(database_url: str) -> Config:
    cfg = Config()
    cfg.set_main_option("script_location", str(ALEMBIC_DIR))
    cfg.set_main_option("prepend_sys_path", str(REPO_ROOT))
    cfg.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))
    cfg.attributes["database_url"] = database_url
    return cfg


def is_sqlite(database_url: str) -> bool:
    return database_url.startswith("sqlite:")


def sqlite_path(database_url: str) -> Path | None:
    if not is_sqlite(database_url):
        return None
    prefix = "sqlite:///"
    if not database_url.startswith(prefix):
        return None
    return Path(database_url[len(prefix) :])


def current_revision(settings: Settings) -> str | None:
    engine = create_engine(settings.resolved_database_url, future=True)
    try:
        if not inspect(engine).has_table("alembic_version"):
            return None
        with engine.connect() as conn:
            return MigrationContext.configure(conn).get_current_revision()
    finally:
        engine.dispose()


def _legacy_revision(engine) -> str | None:
    """Map a pre-Alembic database to the revision whose schema it already has."""
    inspector = inspect(engine)
    if not inspector.has_table("simulation_runs"):
        return None
    if not inspector.has_table("benchmarks"):
        return BASELINE_REVISION
    run_fks = inspector.get_foreign_keys("simulation_events")
    if any(fk.get("referred_table") == "simulation_runs" for fk in run_fks):
        return HEAD_REVISION
    return "0002_v2_benchmarks"


def backup_sqlite(database_url: str, *, label: str = "pre-migration") -> Path | None:
    """Checkpoint WAL and copy the SQLite file into ``<db_dir>/backups``."""
    path = sqlite_path(database_url)
    if path is None or not path.exists() or path.stat().st_size == 0:
        return None
    try:
        with sqlite3.connect(str(path), timeout=10) as conn:
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    except sqlite3.Error:
        pass
    backup_dir = path.parent / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    destination = backup_dir / f"{path.stem}-{label}-{stamp}-{uuid.uuid4().hex[:8]}.db"
    destination.write_bytes(path.read_bytes())
    return destination


def ensure_schema(settings: Settings, *, backup: bool = True) -> str:
    """Bring the configured database to ``HEAD_REVISION``; return the revision."""
    url = settings.resolved_database_url
    cfg = alembic_config(url)
    engine = create_engine(url, future=True)
    try:
        inspector = inspect(engine)
        has_version = inspector.has_table("alembic_version")
        legacy = None if has_version else _legacy_revision(engine)
        script = ScriptDirectory.from_config(cfg)
        head = script.get_current_head() or HEAD_REVISION
        start = legacy
        if has_version:
            with engine.connect() as conn:
                start = MigrationContext.configure(conn).get_current_revision()
        if start == head:
            return start
        if backup and is_sqlite(url):
            backup_sqlite(url)
        if legacy is not None:
            command.stamp(cfg, legacy)
        command.upgrade(cfg, "head")
        return head
    finally:
        engine.dispose()


def run_upgrade(settings: Settings, revision: str = "head", *, backup: bool = True) -> None:
    url = settings.resolved_database_url
    if backup and is_sqlite(url):
        backup_sqlite(url, label=f"pre-upgrade-{revision}")
    command.upgrade(alembic_config(url), revision)


def run_downgrade(settings: Settings, revision: str, *, backup: bool = True) -> None:
    url = settings.resolved_database_url
    if backup and is_sqlite(url):
        backup_sqlite(url, label=f"pre-downgrade-{revision}")
    command.downgrade(alembic_config(url), revision)
