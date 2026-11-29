"""System status, simulator inventory, maps and live-session status."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from backend.app.api.deps import get_app_settings, get_db, get_simulation
from backend.app.core.config import Settings
from backend.app.schemas.responses import SessionResponse, SimulatorInfo, SystemStatusResponse
from backend.app.services import system_service
from backend.app.services.simulation_service import SimulationService
from backend.app.storage.database import Database
from simulation.local_simulator.maps import MAPS_DIR, load_map

router = APIRouter(tags=["system"])


@router.get(
    "/system/status",
    response_model=SystemStatusResponse,
    summary="Runtime, resource and database status",
)
def system_status(
    request: Request,
    db: Database = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    simulation: SimulationService = Depends(get_simulation),
):
    return system_service.system_status(db, settings, simulation, request.app.state.started_at)


@router.get(
    "/simulators",
    response_model=list[SimulatorInfo],
    summary="Available simulation backends (local, CARLA, SUMO, ROS 2)",
)
def simulators(settings: Settings = Depends(get_app_settings)):
    return system_service.simulator_status(settings)


@router.get(
    "/simulator/status",
    response_model=SessionResponse,
    summary="Current live simulation session status and latest frame",
)
def simulator_status(simulation: SimulationService = Depends(get_simulation)):
    return simulation.status()


@router.get("/simulator/world", summary="Map geometry for the viewport")
def simulator_world(
    map_id: str | None = Query(default=None, max_length=80),
    simulation: SimulationService = Depends(get_simulation),
):
    try:
        return simulation.world(map_id)
    except FileNotFoundError:
        raise HTTPException(
            status_code=404, detail={"error": {"code": "not_found", "message": "map not found"}}
        )


@router.get("/maps", summary="Map library")
def maps() -> list[dict]:
    items = []
    for path in sorted(MAPS_DIR.glob("*.json")):
        data = load_map(path.stem)
        items.append(
            {
                "id": data.id,
                "name": data.name,
                "description": data.description,
                "bounds": data.bounds,
                "lane_count": len(data.lanes),
                "traffic_lights": len(data.traffic_lights),
                "crosswalks": len(data.crosswalks),
                "signs": len(data.signs),
            }
        )
    return items
