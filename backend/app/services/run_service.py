"""Headless scenario execution, evidence generation and reproducibility checks."""

from __future__ import annotations

import json
import logging

from backend.app.core.config import Settings
from backend.app.core.errors import APIError, bad_request, conflict
from backend.app.core.ids import new_id, now_iso
from backend.app.models.registry import DEFAULT_RUN_MODEL
from backend.app.services.evidence import build_evidence
from backend.app.simulator.runtime import Overrides, runtime_from_ids
from backend.app.storage import repositories as repo
from backend.app.storage.database import Database
from simulation.local_simulator.profiles import VehicleProfile, load_profile, profile_from_dict

logger = logging.getLogger("app.runs")


def resolve_profile(db: Database, profile_id: str) -> VehicleProfile:
    """Resolve a built-in profile from disk or a custom profile stored in SQLite."""
    try:
        return load_profile(profile_id)
    except FileNotFoundError:
        return profile_from_dict(repo.get_vehicle_profile(db, profile_id))


def drain_runtime(db: Database, run_id: str, runtime) -> None:
    for event in runtime.pending_events:
        repo.add_event(
            db,
            run_id,
            t=event["t"],
            event_type=event["type"],
            severity=event.get("severity", "info"),
            message=event["message"],
            data=event.get("data"),
        )
    for event in runtime.pending_safety_events:
        repo.add_safety_event(
            db,
            run_id,
            t=event["t"],
            rule=event["rule"],
            severity=event["severity"],
            message=event["message"],
            data=event.get("data"),
        )
        if event["rule"] == "sensor_failure":
            repo.add_sensor_record(
                db,
                run_id,
                t=event["t"],
                sensor=event.get("data", {}).get("sensor", "unknown"),
                status="unhealthy",
                detail=event.get("data"),
            )
    runtime.pending_events.clear()
    runtime.pending_safety_events.clear()


def persist_run_result(
    db: Database, settings: Settings, run_id: str, runtime, status: str = "completed"
) -> dict:
    summary = runtime.finalize()
    if status == "stopped":
        summary["outcome"] = "aborted"
    repo.finish_run(
        db,
        run_id,
        status=status,
        finished_at=now_iso(),
        duration_s=summary["metrics"].get("simulation_duration_s", 0.0),
        distance_m=runtime.evaluator.final_distance,
        summary=summary,
    )
    for metric in summary.get("metric_definitions", []):
        repo.add_metric(db, run_id, metric)
    evidence = build_evidence(db, settings, run_id)
    summary["evidence"] = {
        "report_id": evidence["report_id"],
        "directory": evidence["directory"],
        "files": evidence["files"],
    }
    db.execute(
        "UPDATE simulation_runs SET summary_json = ? WHERE id = ?", (json.dumps(summary), run_id)
    )
    return {"run_id": run_id, "summary": summary, "evidence": evidence}


def execute_run(
    db: Database,
    settings: Settings,
    *,
    scenario: dict,
    profile_id: str,
    overrides: Overrides | None = None,
    session_id: str | None = None,
    model_id: str = DEFAULT_RUN_MODEL,
) -> dict:
    profile = resolve_profile(db, profile_id)
    try:
        runtime = runtime_from_ids(
            scenario=scenario,
            profile_id=profile_id,
            model_id=model_id,
            overrides=overrides,
            profile=profile,
        )
    except (ValueError, FileNotFoundError) as exc:
        raise bad_request(str(exc))

    run_id = new_id("run")
    repo.create_run(
        db,
        {
            "id": run_id,
            "session_id": session_id,
            "scenario_id": scenario["scenario_id"],
            "profile_id": profile_id,
            "model_id": model_id,
            "perception_mode": runtime.perception_config.mode,
            "seed": int(scenario["random_seed"]),
            "status": "running",
            "started_at": now_iso(),
            "config": {
                "overrides": {
                    "seed": overrides.seed if overrides else None,
                    "time_limit": overrides.time_limit if overrides else None,
                    "ego_speed_kmh": overrides.ego_speed_kmh if overrides else None,
                    "weather": overrides.weather if overrides else None,
                    "perception_mode": overrides.perception_mode if overrides else None,
                    "dt": overrides.dt if overrides else None,
                }
            },
        },
    )
    runtime.set_ids(run_id, session_id)
    try:
        runtime.run_to_completion()
    except Exception as exc:  # noqa: BLE001 - persist failure evidence honestly
        logger.exception("run_failed", extra={"run_id": run_id})
        drain_runtime(db, run_id, runtime)
        repo.finish_run(
            db,
            run_id,
            status="failed",
            finished_at=now_iso(),
            duration_s=runtime.sim.sim_time,
            distance_m=runtime.sim.distance_m,
            summary={"error": str(exc), "scenario_id": scenario["scenario_id"]},
        )
        raise APIError(500, "run_failed", f"Simulation run failed: {exc}")
    drain_runtime(db, run_id, runtime)
    result = persist_run_result(db, settings, run_id, runtime)
    logger.info(
        "run_completed",
        extra={
            "run_id": run_id,
            "scenario": scenario["scenario_id"],
            "outcome": result["summary"]["outcome"],
        },
    )
    return result


def run_scenario(
    db: Database,
    settings: Settings,
    scenario_id: str,
    *,
    profile_id: str | None = None,
    seed: int | None = None,
    perception_mode: str | None = None,
    time_limit: float | None = None,
    ego_speed_kmh: float | None = None,
    weather: dict | None = None,
    dt: float | None = None,
) -> dict:
    scenario = repo.get_scenario_spec(db, scenario_id)
    overrides = Overrides(
        seed=seed,
        time_limit=time_limit,
        weather=weather,
        perception_mode=perception_mode,
        ego_speed_kmh=ego_speed_kmh,
        dt=dt,
    )
    return execute_run(
        db,
        settings,
        scenario=scenario,
        profile_id=profile_id or scenario["vehicle_profile"],
        overrides=overrides,
    )


def batch_run(
    db: Database,
    settings: Settings,
    *,
    scenario_ids: list[str],
    repeats: int = 1,
    seed_start: int | None = None,
    perception_mode: str | None = None,
    profile_id: str | None = None,
) -> list[dict]:
    if not 1 <= repeats <= 10:
        raise bad_request("repeats must be within [1, 10]")
    results = []
    for scenario_id in scenario_ids:
        scenario = repo.get_scenario_spec(db, scenario_id)
        base_seed = seed_start if seed_start is not None else int(scenario["random_seed"])
        for index in range(repeats):
            overrides = Overrides(seed=base_seed + index, perception_mode=perception_mode)
            result = execute_run(
                db,
                settings,
                scenario=scenario,
                profile_id=profile_id or scenario["vehicle_profile"],
                overrides=overrides,
            )
            results.append(
                {
                    "run_id": result["run_id"],
                    "scenario_id": scenario_id,
                    "scenario_name": scenario["scenario_name"],
                    "seed": base_seed + index,
                    "outcome": result["summary"]["outcome"],
                    "success": result["summary"]["success"],
                    "metrics": {
                        "route_completion_pct": result["summary"]["metrics"][
                            "route_completion_pct"
                        ],
                        "collision_count": result["summary"]["metrics"]["collision_count"],
                        "lane_violation_count": result["summary"]["metrics"][
                            "lane_violation_count"
                        ],
                        "emergency_stop_events": result["summary"]["metrics"][
                            "emergency_stop_events"
                        ],
                    },
                }
            )
    return results


def verify_reproducibility(db: Database, settings: Settings, run_id: str) -> dict:
    run = repo.get_run(db, run_id)
    if run["status"] != "completed":
        raise conflict("Reproducibility can only be verified for completed runs.")
    scenario = repo.get_scenario_spec(db, run["scenario_id"])
    summary = run["summary"]
    config = summary.get("simulation_config", {}) or {}
    stored_overrides = config.get("overrides", {}) or {}
    overrides = Overrides(
        seed=int(run["seed"]),
        time_limit=stored_overrides.get("time_limit"),
        ego_speed_kmh=stored_overrides.get("ego_speed_kmh"),
        weather=stored_overrides.get("weather"),
        perception_mode=run["perception_mode"],
        dt=config.get("dt_s"),
    )
    try:
        runtime = runtime_from_ids(
            scenario=scenario,
            profile_id=run["profile_id"],
            model_id=run["model_id"],
            overrides=overrides,
            profile=resolve_profile(db, run["profile_id"]),
        )
    except (ValueError, FileNotFoundError) as exc:
        raise bad_request(str(exc))
    runtime.set_ids(f"verify_{run_id}", None)
    repeat_summary = runtime.run_to_completion()
    original_hash = run["summary"].get("reproducibility", {}).get("telemetry_hash")
    repeat_hash = repeat_summary["reproducibility"]["telemetry_hash"]
    reproducible = bool(original_hash) and original_hash == repeat_hash
    summary.setdefault("reproducibility", {})
    summary["reproducibility"].update(
        {
            "verified": reproducible,
            "repeat_telemetry_hash": repeat_hash,
            "verified_at": now_iso(),
            "comparison": "same seed, same configuration, in-process repeat",
        }
    )
    summary["metrics"]["reproducibility_verified"] = 1.0 if reproducible else 0.0
    db.execute(
        "UPDATE simulation_runs SET summary_json = ? WHERE id = ?", (json.dumps(summary), run_id)
    )
    db.execute(
        "UPDATE performance_metrics SET value = ? WHERE run_id = ? AND name = 'reproducibility_verified'",
        (1.0 if reproducible else 0.0, run_id),
    )
    return {
        "run_id": run_id,
        "seed": run["seed"],
        "original_hash": original_hash,
        "repeat_hash": repeat_hash,
        "reproducible": reproducible,
        "repeat_ticks": repeat_summary["ticks"],
        "repeat_outcome": repeat_summary["outcome"],
    }


def export_payload(
    db: Database, settings: Settings, run_id: str, fmt: str, kind: str
) -> tuple[str, bytes, str]:
    from pathlib import Path

    run_dir = Path(settings.reports_dir) / run_id
    if kind == "evidence" or fmt == "json":
        evidence_path = run_dir / "evidence.json"
        if not evidence_path.exists():
            build_evidence(db, settings, run_id)
        filename = f"{run_id}_evidence.json"
        return filename, evidence_path.read_bytes(), "application/json"
    if fmt == "csv":
        csv_path = run_dir / ("events.csv" if kind == "events" else "metrics.csv")
        if not csv_path.exists():
            build_evidence(db, settings, run_id)
        filename = f"{run_id}_{kind}.csv"
        return filename, csv_path.read_bytes(), "text/csv"
    raise bad_request("format must be 'json' or 'csv'")
