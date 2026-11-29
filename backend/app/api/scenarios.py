"""Scenario library, custom scenarios and scenario execution."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status

from backend.app.api.deps import get_app_settings, get_db
from backend.app.core.config import Settings
from backend.app.schemas.requests import BatchRunRequest, RunScenarioRequest, ScenarioRequest
from backend.app.schemas.responses import (
    BatchRunResponse,
    ScenarioDetailResponse,
    ScenarioSummaryResponse,
)
from backend.app.services import run_service
from backend.app.storage import repositories as repo
from backend.app.storage.database import Database

router = APIRouter(tags=["scenarios"])


@router.get(
    "/scenarios", response_model=list[ScenarioSummaryResponse], summary="List the scenario library"
)
def list_scenarios(db: Database = Depends(get_db)):
    return repo.list_scenario_summaries(db)


@router.get(
    "/scenarios/{scenario_id}",
    response_model=ScenarioDetailResponse,
    summary="Get a full scenario specification",
)
def get_scenario(scenario_id: str, db: Database = Depends(get_db)):
    return repo.get_scenario_spec(db, scenario_id)


@router.post(
    "/scenarios",
    response_model=ScenarioDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a custom scenario from a full specification",
)
def create_scenario(payload: ScenarioRequest, db: Database = Depends(get_db)):
    return repo.create_scenario(db, payload.model_dump())


@router.post(
    "/scenarios/batch-run",
    response_model=BatchRunResponse,
    summary="Run a batch of scenarios with reproducible seeds",
)
def batch_run(
    payload: BatchRunRequest,
    db: Database = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
):
    results = run_service.batch_run(
        db,
        settings,
        scenario_ids=payload.scenario_ids,
        repeats=payload.repeats,
        seed_start=payload.seed_start,
        perception_mode=payload.perception_mode,
        profile_id=payload.profile_id,
    )
    return {
        "requested": len(payload.scenario_ids) * payload.repeats,
        "executed": len(results),
        "results": results,
    }


@router.post(
    "/scenarios/{scenario_id}/run",
    summary="Execute a scenario headlessly and produce an evidence package",
)
def run_scenario(
    scenario_id: str,
    payload: RunScenarioRequest | None = None,
    db: Database = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
):
    payload = payload or RunScenarioRequest()
    weather = payload.weather.model_dump(exclude_none=True) if payload.weather else None
    result = run_service.run_scenario(
        db,
        settings,
        scenario_id,
        profile_id=payload.profile_id,
        seed=payload.seed,
        perception_mode=payload.perception_mode,
        time_limit=payload.time_limit,
        ego_speed_kmh=payload.ego_speed_kmh,
        weather=weather,
        dt=payload.dt,
    )
    return {
        "run_id": result["run_id"],
        "outcome": result["summary"].get("outcome"),
        "success": result["summary"].get("success"),
        "done_reason": result["summary"].get("done_reason"),
        "metrics": result["summary"].get("metrics"),
        "checks": result["summary"].get("checks"),
        "evidence": result["evidence"],
    }
