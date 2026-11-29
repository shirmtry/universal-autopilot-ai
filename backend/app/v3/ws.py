"""Session-scoped V3 WebSocket streams."""

from __future__ import annotations

import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from backend.app.v3.orchestrator import V3SessionService
from backend.app.v3.streams import V3StreamManager

logger = logging.getLogger("app.v3.ws")
router = APIRouter(tags=["v3-streams"])


async def _stream(websocket: WebSocket, channel: str, session_id: str) -> None:
    v3: V3SessionService = websocket.app.state.v3
    streams: V3StreamManager = websocket.app.state.v3_streams
    try:
        v3.get(session_id)
    except Exception:  # noqa: BLE001 - unknown session must not handshake
        await websocket.close(code=4404)
        return
    await streams.connect(channel, session_id, websocket)
    streams.publish_threadsafe(channel, session_id, v3.latest(session_id, channel))
    try:
        while True:
            message = await websocket.receive_text()
            if message.strip().lower() in ("status", "ping"):
                streams.publish_threadsafe(channel, session_id, v3.latest(session_id, channel))
    except WebSocketDisconnect:
        pass
    except Exception:  # noqa: BLE001 - a broken client must not break the server
        logger.debug("v3_ws_client_error", exc_info=True)
    finally:
        streams.disconnect(channel, session_id, websocket)


@router.websocket("/ws/v3/simulation/{session_id}")
async def simulation_stream(websocket: WebSocket, session_id: str) -> None:
    await _stream(websocket, "simulation", session_id)


@router.websocket("/ws/v3/sensors/{session_id}")
async def sensors_stream(websocket: WebSocket, session_id: str) -> None:
    await _stream(websocket, "sensors", session_id)


@router.websocket("/ws/v3/telemetry/{session_id}")
async def telemetry_stream(websocket: WebSocket, session_id: str) -> None:
    await _stream(websocket, "telemetry", session_id)
