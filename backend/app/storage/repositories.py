"""Repository functions over the SQLite database."""

from __future__ import annotations

import json

from backend.app.core.errors import APIError, conflict, not_found
from simulation.local_simulator.profiles import validate_profile
from simulation.local_simulator.scenarios import scenario_summary, validate_scenario

from .database import Database


def _profile_row(row: dict) -> dict:
    spec = json.loads(row["spec_json"])
    spec["is_builtin"] = bool(row["is_builtin"])
    spec["created_at"] = row["created_at"]
    return spec


# --------------------------------------------------------------------- profiles
def list_vehicle_profiles(db: Database) -> list[dict]:
    rows = db.fetchall("SELECT * FROM vehicle_profiles ORDER BY is_builtin DESC, name")
    return [_profile_row(row) for row in rows]


def get_vehicle_profile(db: Database, profile_id: str) -> dict:
    row = db.fetchone("SELECT * FROM vehicle_profiles WHERE id = ?", (profile_id,))
    if row is None:
        raise not_found("vehicle profile", profile_id)
    return _profile_row(row)


def create_vehicle_profile(db: Database, raw: dict) -> dict:
    errors = validate_profile(raw)
    if errors:
        raise APIError(422, "invalid_profile", "Vehicle profile failed validation.", errors)
    existing = db.fetchone("SELECT id FROM vehicle_profiles WHERE id = ?", (raw["id"],))
    if existing:
        raise conflict(f"Vehicle profile '{raw['id']}' already exists.")
    from backend.app.core.ids import now_iso

    raw = dict(raw)
    raw["simulated"] = True
    db.execute(
        "INSERT INTO vehicle_profiles(id, name, category, simulated, is_builtin, spec_json, created_at)"
        " VALUES(?,?,?,?,?,?,?)",
        (raw["id"], raw["name"], raw["category"], 1, 0, json.dumps(raw), now_iso()),
    )
    return get_vehicle_profile(db, raw["id"])


def update_vehicle_profile(db: Database, profile_id: str, raw: dict) -> dict:
    row = db.fetchone("SELECT * FROM vehicle_profiles WHERE id = ?", (profile_id,))
    if row is None:
        raise not_found("vehicle profile", profile_id)
    if row["is_builtin"]:
        raise conflict("Built-in vehicle profiles are read-only; duplicate it as a custom profile.")
    raw = dict(raw)
    raw["id"] = profile_id
    errors = validate_profile(raw)
    if errors:
        raise APIError(422, "invalid_profile", "Vehicle profile failed validation.", errors)
    db.execute(
        "UPDATE vehicle_profiles SET name = ?, category = ?, spec_json = ? WHERE id = ?",
        (raw["name"], raw["category"], json.dumps(raw), profile_id),
    )
    return get_vehicle_profile(db, profile_id)


def delete_vehicle_profile(db: Database, profile_id: str) -> None:
    row = db.fetchone("SELECT * FROM vehicle_profiles WHERE id = ?", (profile_id,))
    if row is None:
        raise not_found("vehicle profile", profile_id)
    if row["is_builtin"]:
        raise conflict("Built-in vehicle profiles cannot be deleted.")
    db.execute("DELETE FROM vehicle_profiles WHERE id = ?", (profile_id,))


# -------------------------------------------------------------------- scenarios
def get_scenario_spec(db: Database, scenario_id: str) -> dict:
    row = db.fetchone("SELECT * FROM scenarios WHERE scenario_id = ?", (scenario_id,))
    if row is None:
        raise not_found("scenario", scenario_id)
    return json.loads(row["spec_json"])


def list_scenario_summaries(db: Database) -> list[dict]:
    rows = db.fetchall("SELECT * FROM scenarios ORDER BY scenario_id")
    return [scenario_summary(json.loads(row["spec_json"])) for row in rows]


def create_scenario(db: Database, raw: dict) -> dict:
    known_profiles = {row["id"] for row in db.fetchall("SELECT id FROM vehicle_profiles")}
    errors = validate_scenario(raw, profile_ids=known_profiles)
    if errors:
        raise APIError(422, "invalid_scenario", "Scenario failed validation.", errors)
    existing = db.fetchone(
        "SELECT scenario_id FROM scenarios WHERE scenario_id = ?", (raw["scenario_id"],)
    )
    if existing:
        raise conflict(f"Scenario '{raw['scenario_id']}' already exists.")
    from backend.app.core.ids import now_iso

    db.execute(
        "INSERT INTO scenarios(scenario_id, name, difficulty, map_id, spec_json, created_at)"
        " VALUES(?,?,?,?,?,?)",
        (
            raw["scenario_id"],
            raw["scenario_name"],
            raw["difficulty"],
            raw["map_id"],
            json.dumps(raw),
            now_iso(),
        ),
    )
    return raw


# ---------------------------------------------------------- sessions and runs
def create_session(db: Database, session: dict) -> None:
    db.execute(
        "INSERT INTO simulation_sessions(id, scenario_id, profile_id, model_id, mode, status, seed, config_json, started_at, sim_time)"
        " VALUES(?,?,?,?,?,?,?,?,?,?)",
        (
            session["id"],
            session["scenario_id"],
            session["profile_id"],
            session["model_id"],
            session["mode"],
            session["status"],
            session["seed"],
            json.dumps(session.get("config", {})),
            session["started_at"],
            session.get("sim_time", 0.0),
        ),
    )


def update_session(
    db: Database,
    session_id: str,
    *,
    status: str | None = None,
    sim_time: float | None = None,
    ended_at: str | None = None,
) -> None:
    sets, params = [], []
    if status is not None:
        sets.append("status = ?")
        params.append(status)
    if sim_time is not None:
        sets.append("sim_time = ?")
        params.append(sim_time)
    if ended_at is not None:
        sets.append("ended_at = ?")
        params.append(ended_at)
    if not sets:
        return
    params.append(session_id)
    db.execute(f"UPDATE simulation_sessions SET {', '.join(sets)} WHERE id = ?", tuple(params))


def get_session(db: Database, session_id: str) -> dict | None:
    row = db.fetchone("SELECT * FROM simulation_sessions WHERE id = ?", (session_id,))
    if row:
        row["config"] = json.loads(row.pop("config_json"))
    return row


def create_run(db: Database, run: dict) -> None:
    db.execute(
        "INSERT INTO simulation_runs(id, session_id, scenario_id, profile_id, model_id, perception_mode, seed, status, started_at, sim_config_json)"
        " VALUES(?,?,?,?,?,?,?,?,?,?)",
        (
            run["id"],
            run.get("session_id"),
            run["scenario_id"],
            run["profile_id"],
            run["model_id"],
            run["perception_mode"],
            run["seed"],
            run["status"],
            run["started_at"],
            json.dumps(run.get("config", {})),
        ),
    )


def finish_run(
    db: Database,
    run_id: str,
    *,
    status: str,
    finished_at: str,
    duration_s: float,
    distance_m: float,
    summary: dict,
) -> None:
    db.execute(
        "UPDATE simulation_runs SET status = ?, finished_at = ?, duration_s = ?, distance_m = ?, summary_json = ? WHERE id = ?",
        (status, finished_at, duration_s, distance_m, json.dumps(summary), run_id),
    )


def get_run(db: Database, run_id: str) -> dict:
    row = db.fetchone("SELECT * FROM simulation_runs WHERE id = ?", (run_id,))
    if row is None:
        raise not_found("run", run_id)
    row["config"] = json.loads(row.pop("sim_config_json"))
    row["summary"] = json.loads(row.pop("summary_json") or "{}")
    return row


def list_runs(db: Database, limit: int = 50, scenario_id: str | None = None) -> list[dict]:
    if scenario_id:
        rows = db.fetchall(
            "SELECT * FROM simulation_runs WHERE scenario_id = ? ORDER BY started_at DESC LIMIT ?",
            (scenario_id, limit),
        )
    else:
        rows = db.fetchall(
            "SELECT * FROM simulation_runs ORDER BY started_at DESC LIMIT ?", (limit,)
        )
    for row in rows:
        row["config"] = json.loads(row.pop("sim_config_json"))
        row["summary"] = json.loads(row.pop("summary_json") or "{}")
    return rows


def add_event(
    db: Database,
    run_id: str,
    *,
    t: float,
    event_type: str,
    severity: str,
    message: str,
    data: dict | None = None,
) -> None:
    db.execute(
        "INSERT INTO simulation_events(run_id, t, type, severity, message, data_json) VALUES(?,?,?,?,?,?)",
        (run_id, t, event_type, severity, message, json.dumps(data or {})),
    )


def add_safety_event(
    db: Database,
    run_id: str,
    *,
    t: float,
    rule: str,
    severity: str,
    message: str,
    data: dict | None = None,
) -> None:
    db.execute(
        "INSERT INTO safety_events(run_id, t, rule, severity, message, data_json) VALUES(?,?,?,?,?,?)",
        (run_id, t, rule, severity, message, json.dumps(data or {})),
    )


def add_metric(db: Database, run_id: str, metric: dict) -> None:
    db.execute(
        "INSERT INTO performance_metrics(run_id, name, value, unit, formula, period, source, validity)"
        " VALUES(?,?,?,?,?,?,?,?)",
        (
            run_id,
            metric["name"],
            metric.get("value"),
            metric["unit"],
            metric["formula"],
            metric["period"],
            metric["source"],
            metric["validity"],
        ),
    )


def add_sensor_record(
    db: Database, run_id: str, *, t: float, sensor: str, status: str, detail: dict | None = None
) -> None:
    db.execute(
        "INSERT INTO sensor_records(run_id, t, sensor, status, detail_json) VALUES(?,?,?,?,?)",
        (run_id, t, sensor, status, json.dumps(detail or {})),
    )


def get_events(db: Database, run_id: str, limit: int = 1000) -> list[dict]:
    rows = db.fetchall(
        "SELECT * FROM simulation_events WHERE run_id = ? ORDER BY id LIMIT ?", (run_id, limit)
    )
    for row in rows:
        row["data"] = json.loads(row.pop("data_json"))
    return rows


def get_safety_events(db: Database, run_id: str, limit: int = 1000) -> list[dict]:
    rows = db.fetchall(
        "SELECT * FROM safety_events WHERE run_id = ? ORDER BY id LIMIT ?", (run_id, limit)
    )
    for row in rows:
        row["data"] = json.loads(row.pop("data_json"))
    return rows


def get_metrics(db: Database, run_id: str) -> list[dict]:
    return db.fetchall(
        "SELECT name, value, unit, formula, period, source, validity FROM performance_metrics WHERE run_id = ? ORDER BY id",
        (run_id,),
    )


def add_report(db: Database, report: dict) -> None:
    db.execute(
        "INSERT INTO test_reports(id, run_id, created_at, outcome, pass_fail, evidence_path, files_json)"
        " VALUES(?,?,?,?,?,?,?)",
        (
            report["id"],
            report["run_id"],
            report["created_at"],
            report["outcome"],
            report["pass_fail"],
            report["evidence_path"],
            json.dumps(report["files"]),
        ),
    )


def get_report(db: Database, run_id: str) -> dict | None:
    row = db.fetchone(
        "SELECT * FROM test_reports WHERE run_id = ? ORDER BY created_at DESC LIMIT 1", (run_id,)
    )
    if row:
        row["files"] = json.loads(row.pop("files_json"))
    return row


def list_reports(db: Database, limit: int = 100) -> list[dict]:
    rows = db.fetchall("SELECT * FROM test_reports ORDER BY created_at DESC LIMIT ?", (limit,))
    for row in rows:
        row["files"] = json.loads(row.pop("files_json"))
    return rows


# --------------------------------------------------------------------- settings
def get_settings(db: Database) -> dict:
    rows = db.fetchall("SELECT key, value_json, updated_at FROM settings ORDER BY key")
    return {
        row["key"]: {"value": json.loads(row["value_json"]), "updated_at": row["updated_at"]}
        for row in rows
    }


def set_settings(db: Database, values: dict) -> dict:
    from backend.app.core.ids import now_iso

    stamp = now_iso()
    for key, value in values.items():
        db.execute(
            "INSERT INTO settings(key, value_json, updated_at) VALUES(?,?,?)"
            " ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json, updated_at = excluded.updated_at",
            (key, json.dumps(value), stamp),
        )
    return get_settings(db)


def models_with_versions(db: Database) -> list[dict]:
    rows = db.fetchall("SELECT * FROM ai_models ORDER BY kind, name")
    for row in rows:
        row["validated"] = bool(row["validated"])
        row["metrics"] = json.loads(row.pop("metrics_json"))
        versions = db.fetchall(
            "SELECT version, status, created_at FROM model_versions WHERE model_id = ? ORDER BY created_at DESC",
            (row["id"],),
        )
        row["versions"] = versions
    return rows


# ------------------------------------------------------------------- benchmarks
def _benchmark_row(row: dict) -> dict:
    row = dict(row)
    row["config"] = json.loads(row.pop("config_json"))
    row["results"] = json.loads(row.pop("results_json"))
    return row


def create_benchmark(db: Database, row: dict) -> dict:
    db.execute(
        "INSERT INTO benchmarks(id, name, created_at, status, config_json, results_json)"
        " VALUES(?,?,?,?,?,?)",
        (
            row["id"],
            row["name"],
            row["created_at"],
            row["status"],
            json.dumps(row.get("config", {})),
            json.dumps(row.get("results", {})),
        ),
    )
    return get_benchmark(db, row["id"])


def finish_benchmark(db: Database, benchmark_id: str, status: str, results: dict) -> dict:
    db.execute(
        "UPDATE benchmarks SET status = ?, results_json = ? WHERE id = ?",
        (status, json.dumps(results), benchmark_id),
    )
    return get_benchmark(db, benchmark_id)


def get_benchmark(db: Database, benchmark_id: str) -> dict:
    row = db.fetchone("SELECT * FROM benchmarks WHERE id = ?", (benchmark_id,))
    if row is None:
        raise not_found("benchmark", benchmark_id)
    return _benchmark_row(row)


def list_benchmarks(db: Database, limit: int = 50) -> list[dict]:
    rows = db.fetchall("SELECT * FROM benchmarks ORDER BY created_at DESC LIMIT ?", (limit,))
    return [_benchmark_row(row) for row in rows]
