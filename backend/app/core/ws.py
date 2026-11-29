"""Asyncio WebSocket fan-out with a thread-safe publish API.

Simulation sessions run in worker threads, so `publish_threadsafe` marshals
telemetry frames onto the asyncio event loop before broadcasting them.
"""

from __future__ import annotations

import asyncio
import json
import logging

from fastapi import WebSocket

logger = logging.getLogger("app.ws")


class ConnectionManager:
    def __init__(self, max_queue: int = 120):
        self._connections: set[WebSocket] = set()
        self._queue: asyncio.Queue[str] | None = None
        self._task: asyncio.Task | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._max_queue = max_queue

    async def start(self) -> None:
        self._loop = asyncio.get_running_loop()
        self._queue = asyncio.Queue(maxsize=self._max_queue)
        self._task = asyncio.create_task(self._pump(), name="ws-broadcast")

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        self._task = None

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        self._connections.add(websocket)
        logger.info("ws_client_connected", extra={"clients": len(self._connections)})

    def disconnect(self, websocket: WebSocket) -> None:
        self._connections.discard(websocket)

    @property
    def client_count(self) -> int:
        return len(self._connections)

    async def broadcast(self, message: dict) -> None:
        if self._queue is None:
            return
        payload = json.dumps(message, default=str)
        try:
            self._queue.put_nowait(payload)
        except asyncio.QueueFull:
            try:
                self._queue.get_nowait()
                self._queue.put_nowait(payload)
            except (asyncio.QueueEmpty, asyncio.QueueFull):
                pass

    def publish_threadsafe(self, message: dict) -> None:
        if self._loop is None or self._queue is None or self._loop.is_closed():
            return
        payload = json.dumps(message, default=str)

        def _enqueue():
            try:
                self._queue.put_nowait(payload)
            except asyncio.QueueFull:
                try:
                    self._queue.get_nowait()
                    self._queue.put_nowait(payload)
                except (asyncio.QueueEmpty, asyncio.QueueFull):
                    pass

        try:
            self._loop.call_soon_threadsafe(_enqueue)
        except RuntimeError:
            logger.debug("ws_loop_closed")

    async def _pump(self) -> None:
        assert self._queue is not None
        while True:
            payload = await self._queue.get()
            if not self._connections:
                continue
            dead = []
            for websocket in list(self._connections):
                try:
                    await asyncio.wait_for(websocket.send_text(payload), timeout=1.0)
                except Exception:
                    dead.append(websocket)
            for websocket in dead:
                self.disconnect(websocket)
