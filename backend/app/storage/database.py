"""Persistence layer with Alembic-managed schema.

SQLite is the default local store and uses the standard library driver with
WAL. PostgreSQL can be selected with ``UAA_DATABASE_URL`` and uses psycopg.
Both implementations expose the same small interface consumed by the
repositories: ``execute``, ``executemany``, ``fetchall``, ``fetchone``,
``scalar`` and ``close``.

All SQL uses ``?`` placeholders and portable upsert syntax; the PostgreSQL
backend rewrites placeholders to ``%s`` at the boundary.
"""

from __future__ import annotations

import json
import logging
import sqlite3
import threading
from pathlib import Path

from backend.app.core.config import Settings
from backend.app.core.ids import now_iso
from backend.app.models.registry import load_registry
from backend.app.storage.migrations import ensure_schema
from simulation.local_simulator.profiles import list_profiles
from simulation.local_simulator.scenarios import list_scenarios

logger = logging.getLogger("app.storage")

DEFAULT_SETTINGS = {
    "default_simulator": "local",
    "default_language": "en",
    "simulation": {"tick_hz": 10, "dt": 0.1, "real_time_live": True},
    "sensors": {
        "camera_enabled": True,
        "lidar_enabled": True,
        "perception_mode": "ground_truth",
    },
    "logging": {"level": "INFO", "structured": True},
    "safety": {"emergency_stop_enabled": True, "lane_tolerance_m": 0.3},
}

_BULK_UPSERTS = {
    "vehicle_profiles": (
        "INSERT INTO vehicle_profiles"
        "(id, name, category, simulated, is_builtin, spec_json, created_at)"
        " VALUES(?,?,?,?,?,?,?)"
        " ON CONFLICT(id) DO UPDATE SET name=excluded.name, category=excluded.category,"
        " spec_json=excluded.spec_json WHERE vehicle_profiles.is_builtin = 1"
    ),
    "scenarios": (
        "INSERT INTO scenarios(scenario_id, name, difficulty, map_id, spec_json, created_at)"
        " VALUES(?,?,?,?,?,?)"
        " ON CONFLICT(scenario_id) DO UPDATE SET name=excluded.name,"
        " difficulty=excluded.difficulty, map_id=excluded.map_id, spec_json=excluded.spec_json"
    ),
    "ai_models": (
        "INSERT INTO ai_models"
        "(id, name, version, kind, status, validated, description, metrics_json, created_at)"
        " VALUES(?,?,?,?,?,?,?,?,?)"
        " ON CONFLICT(id) DO UPDATE SET name=excluded.name, version=excluded.version,"
        " kind=excluded.kind, status=excluded.status, validated=excluded.validated,"
        " description=excluded.description, metrics_json=excluded.metrics_json"
    ),
    "model_versions": (
        "INSERT INTO model_versions(id, model_id, version, status, metrics_json, created_at)"
        " VALUES(?,?,?,?,?,?)"
        " ON CONFLICT(id) DO UPDATE SET version=excluded.version, status=excluded.status,"
        " metrics_json=excluded.metrics_json"
    ),
}


def postgres_sql(sql: str) -> str:
    """Translate the internal ``?`` placeholder style for psycopg."""
    return sql.replace("?", "%s")


def seed_reference_data(db) -> None:
    """Insert or refresh built-in profiles, scenarios, models and settings."""
    stamp = now_iso()
    profiles = []
    for profile in list_profiles():
        raw = profile.to_dict()
        profiles.append((profile.id, profile.name, profile.category, 1, 1, json.dumps(raw), stamp))
    scenarios = [
        (
            scenario["scenario_id"],
            scenario["scenario_name"],
            scenario["difficulty"],
            scenario["map_id"],
            json.dumps(scenario),
            stamp,
        )
        for scenario in list_scenarios()
    ]
    models, versions = [], []
    for model in load_registry():
        metrics = json.dumps(model.get("metrics", {}))
        models.append(
            (
                model["id"],
                model["name"],
                model["version"],
                model["kind"],
                model["status"],
                1 if model.get("validated") else 0,
                model["description"],
                metrics,
                stamp,
            )
        )
        versions.append(
            (
                f"{model['id']}@{model['version']}",
                model["id"],
                model["version"],
                model["status"],
                metrics,
                stamp,
            )
        )
    settings_rows = [(key, json.dumps(value), stamp) for key, value in DEFAULT_SETTINGS.items()]

    db.executemany(_BULK_UPSERTS["vehicle_profiles"], profiles)
    db.executemany(_BULK_UPSERTS["scenarios"], scenarios)
    db.executemany(_BULK_UPSERTS["ai_models"], models)
    db.executemany(_BULK_UPSERTS["model_versions"], versions)
    db.executemany(
        "INSERT INTO settings(key, value_json, updated_at) VALUES(?,?,?)"
        " ON CONFLICT(key) DO NOTHING",
        settings_rows,
    )
    logger.info("database_seeded", extra={"profiles": len(profiles), "scenarios": len(scenarios)})


class Database:
    """SQLite backend (default)."""

    backend = "sqlite"

    def __init__(self, settings: Settings):
        if settings.is_postgres:
            raise ValueError("PostgreSQL requires create_database(settings)")
        self.settings = settings
        self.path = Path(settings.db_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        ensure_schema(settings)
        self._conn = sqlite3.connect(str(self.path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA synchronous=NORMAL")
        self._conn.execute("PRAGMA foreign_keys=ON")
        self.seed()

    def initialize(self) -> None:
        ensure_schema(self.settings)
        self.seed()

    def seed(self) -> None:
        seed_reference_data(self)

    # ------------------------------------------------------------------ helpers
    def execute(self, sql: str, params: tuple = ()) -> int:
        with self._lock:
            cur = self._conn.execute(sql, params)
            self._conn.commit()
            return cur.lastrowid or 0

    def executemany(self, sql: str, rows: list[tuple]) -> None:
        with self._lock:
            self._conn.executemany(sql, rows)
            self._conn.commit()

    def fetchall(self, sql: str, params: tuple = ()) -> list[dict]:
        with self._lock:
            cur = self._conn.execute(sql, params)
            return [dict(row) for row in cur.fetchall()]

    def fetchone(self, sql: str, params: tuple = ()) -> dict | None:
        rows = self.fetchall(sql, params)
        return rows[0] if rows else None

    def scalar(self, sql: str, params: tuple = ()):
        row = self.fetchone(sql, params)
        return next(iter(row.values())) if row else None

    def close(self) -> None:
        with self._lock:
            self._conn.close()


class PostgresDatabase:
    """PostgreSQL backend using psycopg (selected via ``UAA_DATABASE_URL``)."""

    backend = "postgresql"

    def __init__(self, settings: Settings):
        from psycopg import connect
        from psycopg.rows import dict_row

        self.settings = settings
        self._lock = threading.RLock()
        ensure_schema(settings)
        url = settings.resolved_database_url.replace("postgresql+psycopg://", "postgresql://")
        if url.startswith("postgres://"):
            url = "postgresql://" + url[len("postgres://") :]
        self._conn = connect(url, row_factory=dict_row, autocommit=False)
        self.seed()

    def initialize(self) -> None:
        ensure_schema(self.settings)
        self.seed()

    def seed(self) -> None:
        seed_reference_data(self)

    def execute(self, sql: str, params: tuple = ()) -> int:
        with self._lock:
            with self._conn.cursor() as cur:
                cur.execute(postgres_sql(sql), params)
                count = cur.rowcount
            self._conn.commit()
            return count

    def executemany(self, sql: str, rows: list[tuple]) -> None:
        with self._lock:
            with self._conn.cursor() as cur:
                cur.executemany(postgres_sql(sql), rows)
            self._conn.commit()

    def fetchall(self, sql: str, params: tuple = ()) -> list[dict]:
        with self._lock:
            with self._conn.cursor() as cur:
                cur.execute(postgres_sql(sql), params)
                return [dict(row) for row in cur.fetchall()]

    def fetchone(self, sql: str, params: tuple = ()) -> dict | None:
        rows = self.fetchall(sql, params)
        return rows[0] if rows else None

    def scalar(self, sql: str, params: tuple = ()):
        row = self.fetchone(sql, params)
        return next(iter(row.values())) if row else None

    def close(self) -> None:
        with self._lock:
            self._conn.close()


def create_database(settings: Settings):
    """Return the configured database backend."""
    return PostgresDatabase(settings) if settings.is_postgres else Database(settings)
