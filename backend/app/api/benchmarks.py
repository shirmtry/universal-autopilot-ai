"""Multi-seed statistical benchmarks and baseline comparison."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, Query, Response

from backend.app.api.deps import get_app_settings, get_db
from backend.app.core.config import Settings
from backend.app.core.errors import bad_request
from backend.app.schemas.requests import BenchmarkCompareRequest, BenchmarkRunRequest
from backend.app.services import benchmark_service
from backend.app.storage import repositories as repo
from backend.app.storage.database import Database

router = APIRouter(tags=["benchmarks"])


@router.post(
    "/benchmarks/run",
    summary="Run a multi-seed statistical benchmark",
)
def run_benchmark(
    payload: BenchmarkRunRequest,
    db: Database = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
):
    return benchmark_service.run_benchmark(
        db,
        settings,
        scenario_ids=payload.scenario_ids,
        seeds=payload.seeds,
        seed_start=payload.seed_start,
        model_id=payload.model_id,
        profile_id=payload.profile_id,
        name=payload.name,
        baseline_benchmark_id=payload.baseline_benchmark_id,
    )


@router.get("/benchmarks", summary="List benchmarks (most recent first)")
def list_benchmarks(limit: int = Query(default=50, ge=1, le=200), db: Database = Depends(get_db)):
    rows = repo.list_benchmarks(db, limit=limit)
    return [
        {
            "benchmark_id": row["id"],
            "name": row["name"],
            "created_at": row["created_at"],
            "status": row["status"],
            "config": row["config"],
            "overall": (row["results"] or {}).get("overall"),
            "scenario_count": len((row["results"] or {}).get("scenarios", [])),
        }
        for row in rows
    ]


@router.get("/benchmarks/{benchmark_id}", summary="Benchmark detail with distributions")
def get_benchmark(benchmark_id: str, db: Database = Depends(get_db)):
    row = repo.get_benchmark(db, benchmark_id)
    return {
        "benchmark_id": row["id"],
        "name": row["name"],
        "created_at": row["created_at"],
        "status": row["status"],
        "config": row["config"],
        **row["results"],
    }


@router.post("/benchmarks/compare", summary="Compare two benchmark result sets")
def compare_benchmarks(payload: BenchmarkCompareRequest, db: Database = Depends(get_db)):
    current = repo.get_benchmark(db, payload.current_id)
    baseline = repo.get_benchmark(db, payload.baseline_id)
    if current["status"] != "completed" or baseline["status"] != "completed":
        raise bad_request("Both benchmarks must be completed before comparison.")
    return benchmark_service.compare_benchmarks(current["results"], baseline["results"])


@router.get("/benchmarks/{benchmark_id}/export", summary="Download benchmark JSON export")
def export_benchmark(benchmark_id: str, db: Database = Depends(get_db)):
    row = repo.get_benchmark(db, benchmark_id)
    payload = {
        "benchmark_id": row["id"],
        "name": row["name"],
        "created_at": row["created_at"],
        "status": row["status"],
        "config": row["config"],
        **row["results"],
    }

    return Response(
        content=json.dumps(payload, indent=2),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="{benchmark_id}_benchmark.json"'},
    )
