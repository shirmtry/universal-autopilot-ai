"""Typed `/api/v3` surface: sessions, sensors, fusion, safety, evidence, benchmarks.

Responses are plain JSON documents. Every capability claim is computed at request
time from an actual detection; nothing is hard-coded to look available.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from backend.app.api.deps import get_app_settings, get_db, get_v3, get_v3_streams
from backend.app.core.config import Settings
from backend.app.core.errors import bad_request, conflict, not_found
from backend.app.models.registry import DEFAULT_RUN_MODEL, model_by_id
from backend.app.schemas.requests import SimulationStartRequest
from backend.app.services.run_service import resolve_profile
from backend.app.simulator.runtime import Overrides
from backend.app.storage import repositories as repo
from backend.app.storage.database import Database
from backend.app.v3.benchmark import list_v3_benchmarks, load_v3_benchmark, run_v3_benchmark
from backend.app.v3.config import SAFETY_BOUNDARY, V3_API_PREFIX, V3_VERSION
from backend.app.v3.contracts import ModelStatus
from backend.app.v3.orchestrator import V3SessionService
from backend.app.v3.pipeline import V3PerceptionPipeline
from backend.app.v3.schemas import V3BenchmarkRequest
from simulation.carla_adapter import CarlaV3Adapter
from simulation.sumo_adapter import SumoAdapter

router = APIRouter(prefix="/v3", tags=["v3"])

CARLA_ADAPTER = CarlaV3Adapter()
SUMO_ADAPTER = SumoAdapter()


def _overrides(payload: SimulationStartRequest) -> Overrides:
    weather = payload.weather.model_dump(exclude_none=True) if payload.weather else None
    return Overrides(
        seed=payload.seed,
        time_limit=payload.time_limit,
        weather=weather,
        perception_mode=payload.perception_mode,
        ego_speed_kmh=payload.ego_speed_kmh,
        dt=payload.dt,
    )


def _models_payload() -> list[dict]:
    pipeline = V3PerceptionPipeline()
    description = pipeline.describe()
    carla = CARLA_ADAPTER.status()
    sumo = SUMO_ADAPTER.status()
    return [
        {
            "id": "lidar_clustering_baseline",
            "sensor": "lidar",
            "status": ModelStatus.DEMONSTRATION.value,
            "trained": False,
            "validated": False,
            "method": description["lidar"]["method"],
            "uses_ground_truth": False,
            "note": description["lidar"]["note"],
        },
        {
            "id": "camera_detector",
            "sensor": "camera",
            "status": ModelStatus.NOT_INSTALLED.value,
            "trained": False,
            "validated": False,
            "method": "none",
            "uses_ground_truth": False,
            "note": description["camera"]["reason"],
        },
        {
            "id": "camera_lidar_fusion_baseline",
            "sensor": "camera+lidar",
            "status": ModelStatus.DEMONSTRATION.value,
            "trained": False,
            "validated": False,
            "method": description["fusion"]["method"],
            "uses_ground_truth": False,
            "note": description["fusion"]["note"],
        },
        {
            "id": "carla_v3_adapter",
            "sensor": "simulator",
            "status": carla["support_status"],
            "trained": False,
            "validated": False,
            "method": "carla_python_api",
            "uses_ground_truth": False,
            "note": carla["reason"],
        },
        {
            "id": "sumo_adapter",
            "sensor": "traffic",
            "status": "AVAILABLE" if sumo["available"] else "NOT_INSTALLED",
            "trained": False,
            "validated": False,
            "method": "traci",
            "uses_ground_truth": False,
            "note": sumo["reason"],
        },
    ]


@router.get("/status", summary="V3 platform status and capability report")
def status(
    settings: Settings = Depends(get_app_settings),
    v3_streams=Depends(get_v3_streams),
):
    carla = CARLA_ADAPTER.detect(probe_server=False)
    carla_state = CARLA_ADAPTER.status()
    carla.update(
        {
            "support_status": carla_state["support_status"],
            "target_version": carla_state["target_version"],
        }
    )
    return {
        "status": "ok",
        "version": V3_VERSION,
        "api_prefix": V3_API_PREFIX,
        "source": "local_simulation",
        "sensor_mode": "lidar_only",
        "capabilities": {
            "local_simulator": {"available": True, "sensor_mode": "lidar_only"},
            "carla": carla,
            "sumo": SUMO_ADAPTER.status(),
            "camera_ingestion": {
                "available": False,
                "reason": "No camera renderer in the local simulator; requires CARLA.",
            },
        },
        "models": _models_payload(),
        "streams": v3_streams.counts(),
        "safety_boundary": SAFETY_BOUNDARY,
        "environment": settings.environment,
    }


@router.get("/models", summary="V3 model and adapter status")
def models():
    return {"models": _models_payload(), "safety_boundary": SAFETY_BOUNDARY}


SCENARIO_GROUP_TAGS = {
    "v3_sensor": "v3-sensor",
    "v3_perception": "v3-perception",
    "v3_safety": "v3-safety",
}


def _scenario_groups(summaries: list[dict]) -> dict[str, list[str]]:
    groups: dict[str, list[str]] = {name: [] for name in SCENARIO_GROUP_TAGS}
    groups["v2_baseline"] = []
    for summary in summaries:
        tags = set(summary.get("tags", []))
        if "v3" in tags:
            for name, tag in SCENARIO_GROUP_TAGS.items():
                if tag in tags:
                    groups[name].append(summary["scenario_id"])
        else:
            groups["v2_baseline"].append(summary["scenario_id"])
    return groups


@router.get("/scenarios", summary="V3 scenario library with sensor/perception/safety groups")
def scenarios(db: Database = Depends(get_db)):
    summaries = repo.list_scenario_summaries(db)
    groups = _scenario_groups(summaries)
    return {
        "scenarios": summaries,
        "groups": groups,
        "counts": {
            "total": len(summaries),
            **{name: len(ids) for name, ids in groups.items()},
        },
        "sensor_mode": "lidar_only",
        "source": "local_simulation",
        "safety_boundary": SAFETY_BOUNDARY,
    }


@router.get("/sessions", summary="List V3 sessions in this process")
def sessions(v3: V3SessionService = Depends(get_v3)):
    return {"sessions": v3.list_sessions()}


@router.post("/sessions/start", summary="Start a V3 LiDAR-only local session")
def start(
    payload: SimulationStartRequest,
    db: Database = Depends(get_db),
    v3: V3SessionService = Depends(get_v3),
):
    if model_by_id(payload.model_id) is None:
        raise bad_request(f"AI model '{payload.model_id}' is not registered.")
    scenario = repo.get_scenario_spec(db, payload.scenario_id)
    profile_id = payload.profile_id or scenario["vehicle_profile"]
    profile = resolve_profile(db, profile_id)
    return v3.start(
        scenario=scenario,
        profile_id=profile_id,
        profile=profile,
        overrides=_overrides(payload),
        real_time=payload.real_time,
        model_id=payload.model_id,
    )


@router.get("/sessions/{session_id}", summary="V3 session status")
def session_status(session_id: str, v3: V3SessionService = Depends(get_v3)):
    return v3.status(session_id)


@router.post("/sessions/{session_id}/pause", summary="Pause a V3 session")
def pause(session_id: str, v3: V3SessionService = Depends(get_v3)):
    return v3.pause(session_id)


@router.post("/sessions/{session_id}/resume", summary="Resume a V3 session")
def resume(session_id: str, v3: V3SessionService = Depends(get_v3)):
    return v3.resume(session_id)


@router.post("/sessions/{session_id}/stop", summary="Stop and finalize a V3 session")
def stop(session_id: str, v3: V3SessionService = Depends(get_v3)):
    return v3.stop(session_id)


@router.post("/sessions/{session_id}/reset", summary="Restart a V3 session configuration")
def reset(session_id: str, v3: V3SessionService = Depends(get_v3)):
    return v3.reset(session_id)


@router.get("/sessions/{session_id}/frame", summary="Latest V3 simulation frame")
def frame(session_id: str, v3: V3SessionService = Depends(get_v3)):
    return v3.latest(session_id, "simulation")


@router.get("/sessions/{session_id}/sensors", summary="Latest V3 sensor frame")
def sensors(session_id: str, v3: V3SessionService = Depends(get_v3)):
    return v3.latest(session_id, "sensors")


@router.get("/sessions/{session_id}/telemetry", summary="Latest V3 telemetry")
def telemetry(session_id: str, v3: V3SessionService = Depends(get_v3)):
    return v3.latest(session_id, "telemetry")


@router.get("/sessions/{session_id}/fusion", summary="Latest V3 fusion output")
def fusion(session_id: str, v3: V3SessionService = Depends(get_v3)):
    session = v3.get(session_id)
    with session.lock:
        return {
            "session_id": session.session_id,
            "frame_id": session.frame_id,
            "fusion": session.latest_fusion,
            "safety_boundary": SAFETY_BOUNDARY,
        }


@router.get("/sessions/{session_id}/safety", summary="Latest V3 safety verdicts")
def safety(session_id: str, v3: V3SessionService = Depends(get_v3)):
    session = v3.get(session_id)
    with session.lock:
        return {
            "session_id": session.session_id,
            "emergency_active": session.safety.emergency_active,
            "latched_reason": session.safety.latched_reason,
            "latest": session.latest_safety,
            "event_count": session.event_count,
            "events_truncated": session.events_truncated,
            "emergency_stop_records": session.emergency.records(),
            "safety_boundary": SAFETY_BOUNDARY,
        }


@router.get("/sessions/{session_id}/evidence", summary="V3 session evidence package")
def session_evidence(session_id: str, v3: V3SessionService = Depends(get_v3)):
    session = v3.get(session_id)
    if session.evidence is None:
        if not session.finalized:
            raise conflict("Evidence is written when the session finalizes; stop the session.")
        raise conflict(
            f"Evidence package could not be written: {session.evidence_error or 'unknown error'}"
        )
    return {
        "session_id": session.session_id,
        "run_id": session.run_id,
        "path": session.evidence.get("path"),
        "files": session.evidence.get("files"),
        "manifest_sha256": session.evidence.get("manifest", {}).get("manifest_sha256"),
        "verification": session.evidence.get("verification"),
        "error": session.evidence_error,
        "safety_boundary": SAFETY_BOUNDARY,
    }


@router.get("/evidence/{run_id}", summary="Verify a V3 evidence package on disk")
def evidence(run_id: str, v3: V3SessionService = Depends(get_v3)):
    return v3.verify_evidence(run_id)


@router.post("/evidence/{run_id}/verify", summary="Re-verify a V3 evidence package")
def verify_evidence(run_id: str, v3: V3SessionService = Depends(get_v3)):
    return v3.verify_evidence(run_id)


@router.post("/benchmarks/run", summary="Run a multi-seed V3 benchmark")
def run_benchmark(
    payload: V3BenchmarkRequest,
    db: Database = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
):
    if model_by_id(payload.model_id or DEFAULT_RUN_MODEL) is None:
        raise bad_request(f"AI model '{payload.model_id}' is not registered.")
    scenarios = [repo.get_scenario_spec(db, scenario_id) for scenario_id in payload.scenario_ids]
    return run_v3_benchmark(
        settings=settings,
        scenarios=scenarios,
        seeds=payload.seeds,
        seed_start=payload.seed_start,
        model_id=payload.model_id,
        profile_id=payload.profile_id,
        name=payload.name,
    )


@router.get("/benchmarks", summary="List V3 benchmark reports")
def benchmarks(
    limit: int = Query(default=50, ge=1, le=200),
    settings: Settings = Depends(get_app_settings),
):
    return {"benchmarks": list_v3_benchmarks(settings, limit=limit)}


@router.get("/benchmarks/{benchmark_id}", summary="Load a V3 benchmark report")
def benchmark(benchmark_id: str, settings: Settings = Depends(get_app_settings)):
    payload = load_v3_benchmark(settings, benchmark_id)
    if payload is None:
        raise not_found("v3 benchmark", benchmark_id)
    return payload
