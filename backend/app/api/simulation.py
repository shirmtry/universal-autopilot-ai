"""Live simulation control.

Every control call is bound to a simulation-session context. The service
rejects any request whose `session_id` is not the currently recognised
simulation instance, which keeps control isolated to virtual vehicles.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from backend.app.api.deps import get_app_settings, get_db, get_simulation
from backend.app.core.config import Settings
from backend.app.core.errors import bad_request, not_found
from backend.app.models.registry import model_by_id
from backend.app.schemas.requests import SessionControlRequest, SimulationStartRequest
from backend.app.schemas.responses import SessionResponse
from backend.app.services.run_service import resolve_profile
from backend.app.services.simulation_service import SimulationService
from backend.app.simulator.runtime import Overrides
from backend.app.storage import repositories as repo
from backend.app.storage.database import Database

router = APIRouter(tags=["simulation"])


def _overrides(payload) -> Overrides:
    weather = payload.weather.model_dump(exclude_none=True) if payload.weather else None
    return Overrides(
        seed=payload.seed,
        time_limit=payload.time_limit,
        weather=weather,
        perception_mode=payload.perception_mode,
        ego_speed_kmh=payload.ego_speed_kmh,
        dt=payload.dt,
    )


@router.post(
    "/simulator/start",
    response_model=SessionResponse,
    summary="Start a live local-simulator session",
)
def start(
    payload: SimulationStartRequest,
    db: Database = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    simulation: SimulationService = Depends(get_simulation),
):
    scenario = repo.get_scenario_spec(db, payload.scenario_id)
    if model_by_id(payload.model_id) is None:
        raise bad_request(f"AI model '{payload.model_id}' is not registered.")
    profile_id = payload.profile_id or scenario["vehicle_profile"]
    profile = resolve_profile(db, profile_id)
    return simulation.start(
        scenario=scenario,
        profile_id=profile_id,
        profile=profile,
        overrides=_overrides(payload),
        real_time=payload.real_time,
        model_id=payload.model_id,
    )


@router.post(
    "/simulator/pause",
    response_model=SessionResponse,
    summary="Pause the active simulation session",
)
def pause(payload: SessionControlRequest, simulation: SimulationService = Depends(get_simulation)):
    return simulation.pause(payload.session_id)


@router.post(
    "/simulator/resume",
    response_model=SessionResponse,
    summary="Resume the active simulation session",
)
def resume(payload: SessionControlRequest, simulation: SimulationService = Depends(get_simulation)):
    return simulation.resume(payload.session_id)


@router.post(
    "/simulator/stop",
    response_model=SessionResponse,
    summary="Stop and finalise the active simulation session",
)
def stop(payload: SessionControlRequest, simulation: SimulationService = Depends(get_simulation)):
    return simulation.stop(payload.session_id)


@router.post(
    "/simulator/reset",
    response_model=SessionResponse,
    summary="Stop and restart the active scenario with the same configuration",
)
def reset(
    payload: SessionControlRequest,
    db: Database = Depends(get_db),
    simulation: SimulationService = Depends(get_simulation),
):
    session = simulation.status()
    if session.get("session_id") != payload.session_id:
        raise not_found("simulation session", payload.session_id)
    scenario = repo.get_scenario_spec(db, session["scenario_id"])
    profile = resolve_profile(db, session["profile_id"])
    return simulation.reset(payload.session_id, scenario=scenario, profile=profile)
