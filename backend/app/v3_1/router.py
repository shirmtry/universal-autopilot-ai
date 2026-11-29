"""Typed `/api/v3_1/carla` surface for CARLA live validation.

Every endpoint reports real service state. Live operations answer 409 when the
hardware gate or the explicit live flag blocks them; fixture data is never
served from this API.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request

from backend.app.core.errors import bad_request, conflict, not_found
from backend.app.v3_1 import V3_1_API_PREFIX, V3_1_VERSION
from backend.app.v3_1.schemas import (
    SessionStartRequest,
    ValidationRequest,
    VehicleDestroyRequest,
    VehicleSpawnRequest,
)
from simulation.carla.lifecycle import CarlaLiveUnavailable
from simulation.carla.scenarios import get_scenario
from simulation.carla.service import CarlaService

router = APIRouter(prefix="/v3_1/carla", tags=["v3.1-carla"])


def get_carla(request: Request) -> CarlaService:
    return request.app.state.carla_v3_1


def _guard(call, *args, **kwargs):
    try:
        return call(*args, **kwargs)
    except CarlaLiveUnavailable as exc:
        raise conflict(str(exc), {"code": "carla_live_unavailable"}) from exc
    except KeyError as exc:
        raise not_found("CARLA resource", str(exc)) from exc
    except LookupError as exc:
        raise conflict(str(exc), {"code": "no_live_measurement"}) from exc
    except ValueError as exc:
        raise bad_request(str(exc)) from exc
    except RuntimeError as exc:
        raise conflict(str(exc), {"code": "carla_session_conflict"}) from exc


def _session_id(session_id: str | None) -> str:
    if not session_id:
        raise bad_request("Query parameter 'session_id' is required.")
    return session_id


@router.get("/status", summary="V3.1 CARLA status and hardware gate")
def status(service: CarlaService = Depends(get_carla)):
    payload = service.status()
    return {**payload, "version": V3_1_VERSION, "api_prefix": V3_1_API_PREFIX}


@router.get("/version", summary="Expected and observed CARLA versions")
def version(service: CarlaService = Depends(get_carla)):
    return _guard(service.versions)


@router.get("/maps", summary="Maps advertised by the connected server")
def maps(service: CarlaService = Depends(get_carla)):
    return _guard(service.maps)


@router.get("/vehicles", summary="Vehicle blueprints and active ego actors")
def vehicles(service: CarlaService = Depends(get_carla)):
    return _guard(service.vehicles)


@router.post("/connect", summary="Open a verified CARLA client/server handshake")
def connect(service: CarlaService = Depends(get_carla)):
    return _guard(service.connect)


@router.post("/disconnect", summary="Stop sessions and disconnect the client")
def disconnect(service: CarlaService = Depends(get_carla)):
    return service.disconnect()


@router.post("/session/start", summary="Start an isolated synchronous session")
def start_session(payload: SessionStartRequest, service: CarlaService = Depends(get_carla)):
    return _guard(service.start_session, payload.model_dump(exclude_none=True))


@router.get("/session/{session_id}", summary="Session status snapshot")
def session(session_id: str, service: CarlaService = Depends(get_carla)):
    return _guard(service.session, session_id)


@router.post("/session/{session_id}/pause", summary="Pause ticking")
def pause_session(session_id: str, service: CarlaService = Depends(get_carla)):
    return _guard(service.pause_session, session_id)


@router.post("/session/{session_id}/resume", summary="Resume ticking")
def resume_session(session_id: str, service: CarlaService = Depends(get_carla)):
    return _guard(service.resume_session, session_id)


@router.post("/session/{session_id}/stop", summary="Destroy actors and disconnect")
def stop_session(session_id: str, service: CarlaService = Depends(get_carla)):
    return _guard(service.stop_session, session_id)


@router.post("/vehicle/spawn", summary="Spawn the virtual ego vehicle")
def spawn_vehicle(payload: VehicleSpawnRequest, service: CarlaService = Depends(get_carla)):
    values = payload.model_dump(exclude={"session_id"}, exclude_none=True)
    return _guard(service.spawn_vehicle, payload.session_id, values)


@router.post("/vehicle/destroy", summary="Destroy the virtual ego vehicle")
def destroy_vehicle(payload: VehicleDestroyRequest, service: CarlaService = Depends(get_carla)):
    return _guard(service.destroy_vehicle, payload.session_id)


@router.get("/sensors", summary="Attached sensor inventory")
def sensors(
    session_id: str | None = Query(default=None), service: CarlaService = Depends(get_carla)
):
    return _guard(service.sensors, _session_id(session_id))


@router.get("/sensors/{sensor_id}", summary="Single sensor details")
def sensor(
    sensor_id: str,
    session_id: str | None = Query(default=None),
    service: CarlaService = Depends(get_carla),
):
    return _guard(service.sensor, _session_id(session_id), sensor_id)


@router.get("/sensors/{sensor_id}/status", summary="Single sensor queue status")
def sensor_status(
    sensor_id: str,
    session_id: str | None = Query(default=None),
    service: CarlaService = Depends(get_carla),
):
    return _guard(service.sensor, _session_id(session_id), sensor_id)


@router.get("/camera/latest", summary="Latest live RGB camera frame metadata")
def camera_latest(
    session_id: str | None = Query(default=None), service: CarlaService = Depends(get_carla)
):
    return _guard(service.camera_latest, _session_id(session_id))


@router.get("/lidar/latest", summary="Latest live LiDAR sweep metadata")
def lidar_latest(
    session_id: str | None = Query(default=None), service: CarlaService = Depends(get_carla)
):
    return _guard(service.lidar_latest, _session_id(session_id))


@router.get("/synchronization/status", summary="Frame-ID synchronization status")
def synchronization(
    session_id: str | None = Query(default=None), service: CarlaService = Depends(get_carla)
):
    return _guard(service.synchronization, _session_id(session_id))


@router.get("/scenarios", summary="Versioned V3.1 scenarios")
def scenarios():
    from simulation.carla.scenarios import scenario_specs

    return {"scenarios": scenario_specs()}


@router.get("/scenarios/{scenario_id}", summary="Single scenario specification")
def scenario(scenario_id: str):
    try:
        return get_scenario(scenario_id)
    except KeyError as exc:
        raise not_found("scenario", scenario_id) from exc


@router.post("/validation/run", summary="Run one live validation and sign evidence")
def run_validation(payload: ValidationRequest, service: CarlaService = Depends(get_carla)):
    return _guard(service.run_validation, payload.model_dump(exclude_none=True))


@router.get("/validation/{run_id}", summary="Stored validation report")
def validation(run_id: str, service: CarlaService = Depends(get_carla)):
    return _guard(service.validation, run_id)


@router.get("/evidence/{run_id}", summary="Evidence manifest and verification")
def evidence(run_id: str, service: CarlaService = Depends(get_carla)):
    return _guard(service.evidence, run_id)


@router.get("/runs", summary="Recorded live validation runs")
def runs(service: CarlaService = Depends(get_carla)):
    return service.list_runs()
