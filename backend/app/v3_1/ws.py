"""Session-scoped V3.1 CARLA WebSocket streams."""

from __future__ import annotations

import asyncio
import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from backend.app.v3_1.streams import CarlaStreamManager
from simulation.carla.service import CarlaService

logger = logging.getLogger("app.v3_1.ws")
router = APIRouter(tags=["v3.1-carla-streams"])


def _latest(service: CarlaService, channel: str, session_id: str) -> dict:
    session = service.get_session(session_id)
    if channel == "session":
        return service.session_summary(session)
    if channel == "camera":
        return session.latest_camera() or {"status": "NO_FRAME", "session_id": session_id}
    if channel == "lidar":
        return session.latest_lidar() or {"status": "NO_SWEEP", "session_id": session_id}
    return {
        "session_id": session_id,
        "telemetry": session.telemetry_tail(30),
        "observation": session.latest_synchronized(),
    }


async def _stream(websocket: WebSocket, channel: str, session_id: str) -> None:
    service: CarlaService = websocket.app.state.carla_v3_1
    streams: CarlaStreamManager = websocket.app.state.v3_1_streams
    try:
        service.get_session(session_id)
    except KeyError:
        await websocket.close(code=4404)
        return
    await streams.connect(channel, session_id, websocket)
    streams.publish_threadsafe(
        channel,
        session_id,
        {"type": f"v3_1_{channel}", "data": _latest(service, channel, session_id)},
    )
    try:
        while True:
            message = (await websocket.receive_text()).strip().lower()
            if message in ("next", "tick"):
                session = service.get_session(session_id)
                if session.state == "RUNNING":
                    try:
                        await asyncio.to_thread(session.tick)
                    except Exception as exc:  # noqa: BLE001 - report, never crash the socket
                        streams.publish_threadsafe(
                            channel,
                            session_id,
                            {"type": "v3_1_error", "error": str(exc)},
                        )
            if message in ("status", "ping", "next", "tick"):
                streams.publish_threadsafe(
                    channel,
                    session_id,
                    {"type": f"v3_1_{channel}", "data": _latest(service, channel, session_id)},
                )
    except WebSocketDisconnect:
        pass
    except Exception:  # noqa: BLE001 - a broken client must not break the server
        logger.debug("v3_1_ws_client_error", exc_info=True)
    finally:
        streams.disconnect(channel, session_id, websocket)


@router.websocket("/ws/v3_1/carla/session/{session_id}")
async def session_stream(websocket: WebSocket, session_id: str) -> None:
    await _stream(websocket, "session", session_id)


@router.websocket("/ws/v3_1/carla/camera/{session_id}")
async def camera_stream(websocket: WebSocket, session_id: str) -> None:
    await _stream(websocket, "camera", session_id)


@router.websocket("/ws/v3_1/carla/lidar/{session_id}")
async def lidar_stream(websocket: WebSocket, session_id: str) -> None:
    await _stream(websocket, "lidar", session_id)


@router.websocket("/ws/v3_1/carla/telemetry/{session_id}")
async def telemetry_stream(websocket: WebSocket, session_id: str) -> None:
    await _stream(websocket, "telemetry", session_id)
