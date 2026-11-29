"""SQLite storage with repeatable schema initialization and seeding.

SQLite is the default local store. All schema statements are idempotent, which
provides a repeatable initialization strategy; PostgreSQL can replace this
layer by re-implementing `Database` behind the same repository functions.
"""

from __future__ import annotations

import json
import logging
import sqlite3
import threading
from pathlib import Path

from backend.app.core.config import Settings
from backend.app.models.registry import load_registry
from simulation.local_simulator.profiles import list_profiles
from simulation.local_simulator.scenarios import list_scenarios

logger = logging.getLogger("app.storage")

SCHEMA = """
CREATE TABLE IF NOT EXISTS schema_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS simulation_sessions (
    id TEXT PRIMARY KEY,
    scenario_id TEXT NOT NULL,
    profile_id TEXT NOT NULL,
    model_id TEXT NOT NULL,
    mode TEXT NOT NULL,
    status TEXT NOT NULL,
    seed INTEGER NOT NULL,
    config_json TEXT NOT NULL DEFAULT '{}',
    started_at TEXT NOT NULL,
    ended_at TEXT,
    sim_time REAL NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS vehicle_profiles (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    simulated INTEGER NOT NULL DEFAULT 1,
    is_builtin INTEGER NOT NULL DEFAULT 0,
    spec_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS scenarios (
    scenario_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    difficulty TEXT NOT NULL,
    map_id TEXT NOT NULL,
    spec_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS simulation_runs (
    id TEXT PRIMARY KEY,
    session_id TEXT,
    scenario_id TEXT NOT NULL,
    profile_id TEXT NOT NULL,
    model_id TEXT NOT NULL,
    perception_mode TEXT NOT NULL,
    seed INTEGER NOT NULL,
    status TEXT NOT NULL,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    duration_s REAL NOT NULL DEFAULT 0,
    distance_m REAL NOT NULL DEFAULT 0,
    sim_config_json TEXT NOT NULL DEFAULT '{}',
    summary_json TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_runs_scenario ON simulation_runs(scenario_id);
CREATE INDEX IF NOT EXISTS idx_runs_started ON simulation_runs(started_at);
CREATE TABLE IF NOT EXISTS simulation_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    t REAL NOT NULL,
    type TEXT NOT NULL,
    severity TEXT NOT NULL,
    message TEXT NOT NULL,
    data_json TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_events_run ON simulation_events(run_id);
CREATE TABLE IF NOT EXISTS safety_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    t REAL NOT NULL,
    rule TEXT NOT NULL,
    severity TEXT NOT NULL,
    message TEXT NOT NULL,
    data_json TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_safety_run ON safety_events(run_id);
CREATE TABLE IF NOT EXISTS performance_metrics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    name TEXT NOT NULL,
    value REAL,
    unit TEXT NOT NULL,
    formula TEXT NOT NULL,
    period TEXT NOT NULL,
    source TEXT NOT NULL,
    validity TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_metrics_run ON performance_metrics(run_id);
CREATE TABLE IF NOT EXISTS ai_models (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    version TEXT NOT NULL,
    kind TEXT NOT NULL,
    status TEXT NOT NULL,
    validated INTEGER NOT NULL DEFAULT 0,
    description TEXT NOT NULL,
    metrics_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS model_versions (
    id TEXT PRIMARY KEY,
    model_id TEXT NOT NULL,
    version TEXT NOT NULL,
    status TEXT NOT NULL,
    metrics_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sensor_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    t REAL NOT NULL,
    sensor TEXT NOT NULL,
    status TEXT NOT NULL,
    detail_json TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS test_reports (
    id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    outcome TEXT NOT NULL,
    pass_fail TEXT NOT NULL,
    evidence_path TEXT NOT NULL,
    files_json TEXT NOT NULL DEFAULT '[]'
);
CREATE INDEX IF NOT EXISTS idx_reports_run ON test_reports(run_id);
CREATE TABLE IF NOT EXISTS benchmarks (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    created_at TEXT NOT NULL,
    status TEXT NOT NULL,
    config_json TEXT NOT NULL DEFAULT '{}',
    results_json TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_benchmarks_created ON benchmarks(created_at);
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""

DEFAULT_SETTINGS = {
    "default_simulator": "local",
    "default_language": "en",
    "simulation": {"tick_hz": 10, "dt": 0.1, "real_time_live": True},
    "sensors": {"camera_enabled": True, "lidar_enabled": True, "perception_mode": "ground_truth"},
    "logging": {"level": "INFO", "structured": True},
    "safety": {"emergency_stop_enabled": True, "lane_tolerance_m": 0.3},
}


class Database:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.path = Path(settings.db_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(self.path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA synchronous=NORMAL")
        self._conn.execute("PRAGMA foreign_keys=ON")
        self.initialize()

    def initialize(self) -> None:
        with self._lock:
            self._conn.executescript(SCHEMA)
            self._conn.execute(
                "INSERT OR REPLACE INTO schema_meta(key, value) VALUES('schema_version', '1')"
            )
            self._conn.commit()
        self.seed()

    def seed(self) -> None:
        from ..core.ids import now_iso

        stamp = now_iso()
        with self._lock:
            for profile in list_profiles():
                raw = profile.to_dict()
                self._conn.execute(
                    "INSERT INTO vehicle_profiles(id, name, category, simulated, is_builtin, spec_json, created_at)"
                    " VALUES(?,?,?,?,?,?,?)"
                    " ON CONFLICT(id) DO UPDATE SET name=excluded.name, category=excluded.category,"
                    " spec_json=excluded.spec_json WHERE vehicle_profiles.is_builtin = 1",
                    (profile.id, profile.name, profile.category, 1, 1, json.dumps(raw), stamp),
                )
            for scenario in list_scenarios():
                self._conn.execute(
                    "INSERT INTO scenarios(scenario_id, name, difficulty, map_id, spec_json, created_at)"
                    " VALUES(?,?,?,?,?,?)"
                    " ON CONFLICT(scenario_id) DO UPDATE SET name=excluded.name,"
                    " difficulty=excluded.difficulty, map_id=excluded.map_id,"
                    " spec_json=excluded.spec_json",
                    (
                        scenario["scenario_id"],
                        scenario["scenario_name"],
                        scenario["difficulty"],
                        scenario["map_id"],
                        json.dumps(scenario),
                        stamp,
                    ),
                )
            for model in load_registry():
                self._conn.execute(
                    "INSERT OR REPLACE INTO ai_models(id, name, version, kind, status, validated, description, metrics_json, created_at)"
                    " VALUES(?,?,?,?,?,?,?,?,?)",
                    (
                        model["id"],
                        model["name"],
                        model["version"],
                        model["kind"],
                        model["status"],
                        1 if model.get("validated") else 0,
                        model["description"],
                        json.dumps(model.get("metrics", {})),
                        stamp,
                    ),
                )
                self._conn.execute(
                    "INSERT OR REPLACE INTO model_versions(id, model_id, version, status, metrics_json, created_at)"
                    " VALUES(?,?,?,?,?,?)",
                    (
                        f"{model['id']}@{model['version']}",
                        model["id"],
                        model["version"],
                        model["status"],
                        json.dumps(model.get("metrics", {})),
                        stamp,
                    ),
                )
            for key, value in DEFAULT_SETTINGS.items():
                self._conn.execute(
                    "INSERT OR IGNORE INTO settings(key, value_json, updated_at) VALUES(?,?,?)",
                    (key, json.dumps(value), stamp),
                )
            self._conn.commit()
        logger.info("database_ready", extra={"path": str(self.path)})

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
