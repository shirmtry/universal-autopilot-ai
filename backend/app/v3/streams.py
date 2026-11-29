"""Session-scoped WebSocket fan-out for the V3 channels."""

from __future__ import annotations

import asyncio
import json
import logging

from fastapi import WebSocket

logger = logging.getLogger("app.v3.streams")

CHANNELS = ("simulation", "sensors", "telemetry")


class V3StreamManager:
    """Fan-out keyed by ``channel:session_id`` with bounded backpressure."""

    def __init__(self, max_queue: int = 120):
        self._loop: asyncio.AbstractEventLoop | None = None
        self._queue: asyncio.Queue[tuple[str, str]] | None = None
        self._task: asyncio.Task | None = None
        self._subscribers: dict[str, set[WebSocket]] = {}
        self._max_queue = max_queue

    async def start(self) -> None:
        self._loop = asyncio.get_running_loop()
        self._queue = asyncio.Queue(maxsize=self._max_queue)
        self._task = asyncio.create_task(self._pump(), name="v3-ws-broadcast")

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        self._task = None
        self._subscribers.clear()

    @staticmethod
    def key(channel: str, session_id: str) -> str:
        if channel not in CHANNELS:
            raise ValueError(f"unknown V3 channel '{channel}'")
        return f"{channel}:{session_id}"

    async def connect(self, channel: str, session_id: str, websocket: WebSocket) -> None:
        await websocket.accept()
        self._subscribers.setdefault(self.key(channel, session_id), set()).add(websocket)
        logger.info("v3_ws_connected", extra={"channel": channel, "session_id": session_id})

    def disconnect(self, channel: str, session_id: str, websocket: WebSocket) -> None:
        key = self.key(channel, session_id)
        subscribers = self._subscribers.get(key)
        if subscribers is not None:
            subscribers.discard(websocket)
            if not subscribers:
                self._subscribers.pop(key, None)

    def client_count(self, channel: str, session_id: str) -> int:
        return len(self._subscribers.get(self.key(channel, session_id), ()))

    def counts(self) -> dict:
        return {key: len(clients) for key, clients in self._subscribers.items() if clients}

    def publish_threadsafe(self, channel: str, session_id: str, message: dict) -> None:
        if self._loop is None or self._queue is None or self._loop.is_closed():
            return
        try:
            key = self.key(channel, session_id)
        except ValueError:
            return
        payload = json.dumps(message, default=str)
        try:
            self._loop.call_soon_threadsafe(self._enqueue, key, payload)
        except RuntimeError:
            logger.debug("v3_ws_loop_closed")

    def _enqueue(self, key: str, payload: str) -> None:
        assert self._queue is not None
        try:
            self._queue.put_nowait((key, payload))
        except asyncio.QueueFull:
            try:
                self._queue.get_nowait()
                self._queue.put_nowait((key, payload))
            except (asyncio.QueueEmpty, asyncio.QueueFull):
                pass

    async def _pump(self) -> None:
        assert self._queue is not None
        while True:
            key, payload = await self._queue.get()
            subscribers = self._subscribers.get(key)
            if not subscribers:
                continue
            dead = []
            for websocket in list(subscribers):
                try:
                    await asyncio.wait_for(websocket.send_text(payload), timeout=1.0)
                except Exception:  # noqa: BLE001 - a broken client must not break the pump
                    dead.append(websocket)
            for websocket in dead:
                self.disconnect_ws(key, websocket)

    def disconnect_ws(self, key: str, websocket: WebSocket) -> None:
        subscribers = self._subscribers.get(key)
        if subscribers is not None:
            subscribers.discard(websocket)
            if not subscribers:
                self._subscribers.pop(key, None)
