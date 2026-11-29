"""Health endpoint (liveness plus database/simulator readiness)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request

from backend.app.api.deps import get_app_settings, get_db, get_simulation
from backend.app.core.config import Settings
from backend.app.core.ids import now_iso
from backend.app.schemas.responses import HealthResponse
from backend.app.services.simulation_service import SimulationService
from backend.app.services.system_service import SAFETY_BOUNDARY
from backend.app.storage.database import Database

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse, summary="Backend health and readiness")
def health(
    request: Request,
    db: Database = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    simulation: SimulationService = Depends(get_simulation),
) -> HealthResponse:
    db.scalar("SELECT 1")
    session = simulation.status()
    manager = getattr(request.app.state, "ws_manager", None)
    return HealthResponse(
        status="ok",
        app=settings.app_name,
        version=settings.version,
        environment=settings.environment,
        timestamp=now_iso(),
        database="ok",
        active_simulator=settings.default_simulator,
        simulation_status=str(session.get("status")),
        active_session_id=session.get("session_id"),
        websocket_clients=manager.client_count if manager else 0,
        safety_boundary=SAFETY_BOUNDARY,
    )
