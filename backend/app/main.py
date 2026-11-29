"""FastAPI application entry point for Universal Autopilot AI.

Simulation-only platform: this backend has no interface to real vehicle
actuators, CAN, OBD-II, ECUs or automotive control networks.
"""

from __future__ import annotations

import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from backend.app.api import (
    analytics,
    benchmarks,
    health,
    models,
    runs,
    scenarios,
    simulation,
    system,
    vehicles,
    ws,
)
from backend.app.api import settings as settings_api
from backend.app.core.config import REPO_ROOT, Settings
from backend.app.core.errors import install_error_handlers
from backend.app.core.logging import configure_logging
from backend.app.core.ws import ConnectionManager
from backend.app.services.simulation_service import SimulationService
from backend.app.services.system_service import SAFETY_BOUNDARY
from backend.app.storage.database import create_database
from backend.app.v3 import router as v3_router
from backend.app.v3 import ws as v3_ws
from backend.app.v3.orchestrator import V3SessionService
from backend.app.v3.streams import V3StreamManager
from backend.app.v3_1 import router as v3_1_router
from backend.app.v3_1 import ws as v3_1_ws
from backend.app.v3_1.streams import CarlaStreamManager
from simulation.carla.service import CarlaService

logger = logging.getLogger("app.main")

DESCRIPTION = (
    "Simulation-first autonomous-driving research platform. It drives only virtual vehicles "
    "inside an isolated local simulator. It cannot control real vehicles and does not write to "
    "CAN, OBD-II, ECUs or automotive control networks. Simulator metrics are not real-world "
    "safety proof."
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = Settings.from_env()
    configure_logging(settings.log_level)
    settings.ensure_directories()
    db = create_database(settings)
    manager = ConnectionManager(max_queue=settings.websocket_max_queue)
    await manager.start()
    v3_streams = V3StreamManager(max_queue=settings.websocket_max_queue)
    await v3_streams.start()
    v3_1_streams = CarlaStreamManager(max_queue=settings.websocket_max_queue)
    await v3_1_streams.start()
    simulation_service = SimulationService(db, settings, broadcaster=manager.publish_threadsafe)
    v3_service = V3SessionService(settings, stream_manager=v3_streams)
    app.state.settings = settings
    app.state.db = db
    app.state.ws_manager = manager
    app.state.simulation = simulation_service
    app.state.v3_streams = v3_streams
    app.state.v3 = v3_service
    app.state.carla_v3_1 = CarlaService()
    app.state.v3_1_streams = v3_1_streams
    app.state.started_at = time.time()
    logger.info("backend_started", extra={"version": settings.version, "db": str(settings.db_path)})
    try:
        yield
    finally:
        app.state.v3.shutdown()
        app.state.simulation.shutdown()
        for session in list(app.state.carla_v3_1.sessions.values()):
            try:
                if session.state in ("RUNNING", "PAUSED"):
                    session.stop()
            except Exception:  # noqa: BLE001 - shutdown must keep going
                logger.debug("carla_session_shutdown_error", exc_info=True)
        await manager.stop()
        await v3_streams.stop()
        await v3_1_streams.stop()
        db.close()
        logger.info("backend_stopped")


def create_app() -> FastAPI:
    settings = Settings.from_env()
    app = FastAPI(
        title="Universal Autopilot AI",
        version=settings.version,
        description=DESCRIPTION + "\n\nSafety boundary: " + SAFETY_BOUNDARY,
        lifespan=lifespan,
        contact={"name": "HUYTKING"},
        license_info={"name": "MIT"},
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    install_error_handlers(app)

    for module in (
        health,
        system,
        simulation,
        vehicles,
        scenarios,
        runs,
        benchmarks,
        models,
        analytics,
        settings_api,
    ):
        app.include_router(module.router, prefix="/api")
    app.include_router(v3_router.router, prefix="/api")
    app.include_router(v3_1_router.router, prefix="/api")
    app.include_router(ws.router)
    app.include_router(v3_ws.router)
    app.include_router(v3_1_ws.router)

    @app.get("/", include_in_schema=False)
    def root():
        return JSONResponse(
            {
                "app": settings.app_name,
                "version": settings.version,
                "api": "/api/health",
                "docs": "/docs",
                "websocket": "/ws/telemetry",
                "v3_api": "/api/v3/status",
                "v3_1_api": "/api/v3_1/carla/status",
                "v3_streams": [
                    "/ws/v3/simulation/{session_id}",
                    "/ws/v3/sensors/{session_id}",
                    "/ws/v3/telemetry/{session_id}",
                ],
                "v3_1_streams": [
                    "/ws/v3_1/carla/session/{session_id}",
                    "/ws/v3_1/carla/camera/{session_id}",
                    "/ws/v3_1/carla/lidar/{session_id}",
                    "/ws/v3_1/carla/telemetry/{session_id}",
                ],
                "safety_boundary": SAFETY_BOUNDARY,
            }
        )

    frontend_dir = REPO_ROOT / "frontend" / "dist"
    assets_dir = frontend_dir / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa_fallback(full_path: str):
        if full_path.startswith(("api/", "ws/")):
            raise HTTPException(status_code=404, detail="Not found")
        index = frontend_dir / "index.html"
        if not index.exists():
            raise HTTPException(
                status_code=404, detail="Frontend build not found. Run npm run dev."
            )
        candidate = (frontend_dir / full_path).resolve()
        if frontend_dir.resolve() in candidate.parents and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(index)

    return app


app = create_app()
