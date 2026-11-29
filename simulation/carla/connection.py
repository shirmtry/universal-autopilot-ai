"""CARLA client connection, world access and health monitoring."""

from __future__ import annotations

import time

from simulation.carla.lifecycle import CarlaLiveUnavailable, _port_open
from simulation.carla_adapter import CarlaV3Adapter


class CarlaConnectionManager:
    def __init__(
        self, host: str, rpc_port: int, expected_version: str = "1.0", timeout_s: float = 10.0
    ):
        self.host = host
        self.rpc_port = rpc_port
        self.expected_version = expected_version
        self.timeout_s = timeout_s
        self.adapter = CarlaV3Adapter(host=host, port=rpc_port)

    def connect(self) -> dict:
        if not _port_open(self.host, self.rpc_port):
            raise CarlaLiveUnavailable(
                f"No CARLA server is accepting RPC on {self.host}:{self.rpc_port}."
            )
        try:
            status = self.adapter.connect(
                timeout_s=self.timeout_s, expected_version=self.expected_version
            )
        except Exception as exc:  # noqa: BLE001 - external process boundary
            raise CarlaLiveUnavailable(f"CARLA handshake failed: {exc}") from exc
        return status

    def disconnect(self) -> None:
        self.adapter.disconnect()

    @property
    def connected(self) -> bool:
        return bool(self.adapter.state.connected)

    def require_connected(self) -> CarlaV3Adapter:
        if not self.connected:
            raise CarlaLiveUnavailable("CARLA is not connected; connect to a live server first.")
        return self.adapter

    def status(self) -> dict:
        payload = self.adapter.status()
        payload["port_open"] = _port_open(self.host, self.rpc_port)
        payload["live_handshake"] = self.connected
        return payload


class CarlaWorldManager:
    def __init__(self, connection: CarlaConnectionManager):
        self.connection = connection

    def list_maps(self) -> list[str]:
        return self.connection.require_connected().list_maps()

    def current_map(self) -> str | None:
        return self.connection.adapter.state.map_name

    def load_map(self, map_name: str) -> dict:
        adapter = self.connection.require_connected()
        available = adapter.list_maps()
        if (
            available
            and map_name not in available
            and not any(map_name in item for item in available)
        ):
            raise ValueError(f"map '{map_name}' is not advertised by the server")
        loader = getattr(adapter.client, "load_world", None)
        if not callable(loader):
            raise CarlaLiveUnavailable("This CARLA client cannot switch maps.")
        adapter.world = loader(map_name)
        adapter.state.map_name = getattr(adapter.world.get_map(), "name", map_name)
        return {"map": adapter.state.map_name, "simulation_only": True}

    def spawn_points(self, limit: int = 50) -> list[dict]:
        return self.connection.require_connected().list_spawn_points()[:limit]


class CarlaHealthMonitor:
    def __init__(self):
        self.last_frame = -1
        self.last_tick_at: float | None = None
        self.last_camera_at: float | None = None
        self.last_lidar_at: float | None = None

    def note_tick(self, frame: int) -> None:
        self.last_frame = int(frame)
        self.last_tick_at = time.time()

    def note_sensor(self, kind: str) -> None:
        if kind == "camera":
            self.last_camera_at = time.time()
        elif kind == "lidar":
            self.last_lidar_at = time.time()

    def check(self, connected: bool, stale_after_s: float = 2.0) -> dict:
        now = time.time()
        stale = {}
        for name, stamp in (("camera", self.last_camera_at), ("lidar", self.last_lidar_at)):
            if stamp is not None and now - stamp > stale_after_s:
                stale[name] = round(now - stamp, 3)
        return {
            "connected": connected,
            "last_frame": self.last_frame,
            "stale_sensors": stale,
            "healthy": connected and not stale,
        }
