"""Evidence package generation (JSON + CSV) for a simulation run."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from backend.app.core.config import Settings
from backend.app.core.ids import new_id, now_iso
from backend.app.core.version import APP_VERSION, source_version
from backend.app.services.evidence_integrity import (
    EVIDENCE_SCHEMA_VERSION,
    MANIFEST_NAME,
    write_manifest,
)
from backend.app.storage import repositories as repo
from backend.app.storage.database import Database


def _write_csv(path: Path, header: list[str], rows: list[list]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)


def build_evidence(db: Database, settings: Settings, run_id: str) -> dict:
    run = repo.get_run(db, run_id)
    summary = run["summary"]
    events = repo.get_events(db, run_id)
    safety = repo.get_safety_events(db, run_id)
    report = repo.get_report(db, run_id)

    run_dir = Path(settings.reports_dir) / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    metrics_path = run_dir / "metrics.csv"
    events_path = run_dir / "events.csv"

    metrics = summary.get("metric_definitions") or repo.get_metrics(db, run_id)
    _write_csv(
        metrics_path,
        ["name", "value", "unit", "formula", "period", "source", "validity"],
        [
            [
                m.get("name"),
                m.get("value"),
                m.get("unit"),
                m.get("formula"),
                m.get("period"),
                m.get("source"),
                m.get("validity"),
            ]
            for m in metrics
        ],
    )
    timeline = []
    for event in events:
        timeline.append(
            {
                "t": event["t"],
                "category": "simulation",
                "type": event["type"],
                "severity": event["severity"],
                "message": event["message"],
                "data": event["data"],
            }
        )
    for event in safety:
        timeline.append(
            {
                "t": event["t"],
                "category": "safety",
                "type": event["rule"],
                "severity": event["severity"],
                "message": event["message"],
                "data": event["data"],
            }
        )
    timeline.sort(key=lambda item: (item["t"], item["category"]))
    _write_csv(
        events_path,
        ["t", "category", "type", "severity", "message", "data_json"],
        [
            [
                e["t"],
                e["category"],
                e["type"],
                e["severity"],
                e["message"],
                json.dumps(e["data"], sort_keys=True),
            ]
            for e in timeline
        ],
    )

    evidence = {
        "evidence_version": "2.0",
        "schema_version": EVIDENCE_SCHEMA_VERSION,
        "generated_at": now_iso(),
        "generator": f"Universal Autopilot AI {APP_VERSION}",
        "source_version": source_version(),
        "safety_boundary": (
            "Simulation-only evidence. No real vehicle, road deployment, CAN, OBD-II or ECU "
            "interface was used. Simulator results do not prove real-world safety."
        ),
        "run": {
            "run_id": run["id"],
            "session_id": run["session_id"],
            "status": run["status"],
            "started_at": run["started_at"],
            "finished_at": run["finished_at"],
            "duration_s": run["duration_s"],
            "distance_m": run["distance_m"],
            "perception_mode": run["perception_mode"],
            "seed": run["seed"],
            "model_id": run["model_id"],
        },
        "scenario": summary.get("scenario"),
        "vehicle_profile": summary.get("profile"),
        "model": summary.get("model"),
        "simulation_configuration": summary.get("simulation_config"),
        "random_seed": run["seed"],
        "event_timeline": timeline,
        "metrics": summary.get("metric_definitions", []),
        "metric_summary": summary.get("metrics", {}),
        "checks": summary.get("checks", []),
        "warnings": summary.get("warnings", []),
        "outcome": summary.get("outcome"),
        "success": summary.get("success"),
        "done_reason": summary.get("done_reason"),
        "reproducibility": summary.get("reproducibility", {}),
        "artifacts": {
            "metrics_csv": "metrics.csv",
            "events_csv": "events.csv",
            "manifest_json": MANIFEST_NAME,
            "report_id": report["id"] if report else None,
        },
    }
    evidence_path = run_dir / "evidence.json"
    evidence_path.write_text(json.dumps(evidence, indent=2), encoding="utf-8")

    write_manifest(
        run_dir,
        run_id,
        [
            ("evidence.json", "evidence"),
            ("metrics.csv", "metrics"),
            ("events.csv", "events"),
        ],
    )

    files = ["evidence.json", "metrics.csv", "events.csv", MANIFEST_NAME]
    report_id = report["id"] if report else new_id("report")
    repo.add_report(
        db,
        {
            "id": report_id,
            "run_id": run_id,
            "created_at": now_iso(),
            "outcome": summary.get("outcome", "unknown"),
            "pass_fail": (
                "aborted"
                if summary.get("outcome") == "aborted"
                else ("pass" if summary.get("success") else "fail")
            ),
            "evidence_path": str(evidence_path),
            "files": files,
        },
    )
    return {
        "run_id": run_id,
        "report_id": report_id,
        "directory": str(run_dir),
        "files": [str(run_dir / name) for name in files],
        "outcome": summary.get("outcome"),
        "success": bool(summary.get("success")),
        "evidence_path": str(evidence_path),
        "metrics_path": str(metrics_path),
        "events_path": str(events_path),
    }


def read_evidence(settings: Settings, run_id: str) -> dict:
    path = Path(settings.reports_dir) / run_id / "evidence.json"
    if not path.exists():
        raise FileNotFoundError(f"evidence for run '{run_id}' not found")
    return json.loads(path.read_text(encoding="utf-8"))
