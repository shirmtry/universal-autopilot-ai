"""Run history, metrics, events, evidence export and reports."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, Query, Response
from fastapi.responses import FileResponse

from backend.app.api.deps import get_app_settings, get_db
from backend.app.core.config import Settings
from backend.app.core.errors import bad_request, not_found
from backend.app.evaluation.metrics import DEFINITIONS
from backend.app.schemas.responses import (
    MetricDefinitionResponse,
    ReportResponse,
    ReproducibilityResponse,
    RunEventsResponse,
    RunRecordResponse,
)
from backend.app.services import run_service
from backend.app.services.evidence import build_evidence
from backend.app.services.evidence_integrity import MANIFEST_NAME, verify_evidence
from backend.app.storage import repositories as repo
from backend.app.storage.database import Database

router = APIRouter(tags=["runs"])


@router.get("/runs", response_model=list[RunRecordResponse], summary="List simulation runs")
def list_runs(
    limit: int = Query(default=50, ge=1, le=500),
    scenario_id: str | None = Query(default=None, max_length=120),
    db: Database = Depends(get_db),
):
    return repo.list_runs(db, limit=limit, scenario_id=scenario_id)


@router.get("/runs/{run_id}", response_model=RunRecordResponse, summary="Run detail")
def get_run(run_id: str, db: Database = Depends(get_db)):
    return repo.get_run(db, run_id)


@router.get(
    "/runs/{run_id}/metrics", response_model=dict, summary="Per-run metrics with definitions"
)
def get_metrics(run_id: str, db: Database = Depends(get_db)):
    run = repo.get_run(db, run_id)
    return {
        "run_id": run_id,
        "metrics": repo.get_metrics(db, run_id),
        "metric_definitions": run["summary"].get("metric_definitions", []),
        "checks": run["summary"].get("checks", []),
        "success": run["summary"].get("success"),
    }


@router.get(
    "/runs/{run_id}/events",
    response_model=RunEventsResponse,
    summary="Simulation and safety event timeline",
)
def get_events(
    run_id: str, limit: int = Query(default=1000, ge=1, le=10000), db: Database = Depends(get_db)
):
    repo.get_run(db, run_id)
    return {
        "run_id": run_id,
        "events": repo.get_events(db, run_id, limit=limit),
        "safety_events": repo.get_safety_events(db, run_id, limit=limit),
    }


@router.post(
    "/runs/{run_id}/verify-reproducibility",
    response_model=ReproducibilityResponse,
    summary="Re-run the scenario with the same seed and compare telemetry hashes",
)
def verify_reproducibility(
    run_id: str, db: Database = Depends(get_db), settings: Settings = Depends(get_app_settings)
):
    return run_service.verify_reproducibility(db, settings, run_id)


@router.get("/runs/{run_id}/export", summary="Download evidence JSON or metrics/events CSV")
def export_run(
    run_id: str,
    fmt: str = Query(default="json", alias="format", pattern="^(json|csv)$"),
    kind: str = Query(default="evidence", pattern="^(evidence|metrics|events)$"),
    db: Database = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
):
    repo.get_run(db, run_id)
    filename, content, media_type = run_service.export_payload(db, settings, run_id, fmt, kind)
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get(
    "/runs/{run_id}/verify-evidence",
    summary="Verify evidence manifest, SHA-256 checksums and schema",
)
def verify_run_evidence(
    run_id: str,
    db: Database = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
):
    repo.get_run(db, run_id)
    run_dir = Path(settings.reports_dir) / run_id
    if not (run_dir / MANIFEST_NAME).exists():
        build_evidence(db, settings, run_id)
    result = verify_evidence(run_dir)
    result["run_id"] = run_id
    return result


@router.get(
    "/reports",
    response_model=list[ReportResponse],
    summary="Generated test reports (evidence packages)",
)
def list_reports(limit: int = Query(default=100, ge=1, le=500), db: Database = Depends(get_db)):
    return repo.list_reports(db, limit=limit)


@router.get("/reports/{run_id}/file/{filename}", summary="Serve an evidence file for a run")
def report_file(
    run_id: str,
    filename: str,
    db: Database = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
):
    allowed = {"evidence.json", "metrics.csv", "events.csv", MANIFEST_NAME}
    if filename not in allowed:
        raise bad_request(
            "file must be one of evidence.json, metrics.csv, events.csv, manifest.json"
        )
    repo.get_run(db, run_id)
    root = Path(settings.reports_dir).resolve()
    target = (root / run_id / filename).resolve()
    if root not in target.parents:
        raise bad_request("invalid report path")
    if not target.exists():
        build_evidence(db, settings, run_id)
    if not target.exists():
        raise not_found("evidence file", filename)
    return FileResponse(target, filename=f"{run_id}_{filename}")


@router.get(
    "/metrics/definitions",
    response_model=list[MetricDefinitionResponse],
    summary="Metric definitions (formula, unit, period, source, validity)",
)
def metric_definitions():
    return [definition.to_dict() for definition in DEFINITIONS]
