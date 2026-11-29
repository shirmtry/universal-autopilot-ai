"""WebSocket telemetry stream for the simulator viewport."""

from __future__ import annotations

import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from backend.app.core.ws import ConnectionManager

logger = logging.getLogger("app.ws")
router = APIRouter(tags=["telemetry"])


@router.websocket("/ws/telemetry")
async def telemetry(websocket: WebSocket) -> None:
    manager: ConnectionManager = websocket.app.state.ws_manager
    simulation = websocket.app.state.simulation
    await manager.connect(websocket)
    try:
        status = simulation.status()
        await websocket.send_json({"type": "session", **status})
        while True:
            message = await websocket.receive_text()
            if message.strip().lower() in ("status", "ping"):
                await websocket.send_json({"type": "session", **simulation.status()})
    except WebSocketDisconnect:
        pass
    except Exception:  # noqa: BLE001 - a broken client must not break the server
        logger.debug("ws_client_error", exc_info=True)
    finally:
        manager.disconnect(websocket)
