"""Optional CARLA adapter.

This adapter is strictly simulation-only. It never communicates with a real
vehicle. When the `carla` Python package and a running CARLA server are not
available, every operation reports `available: false` with a reason. Nothing is
ever reported as connected without a real, successful connection attempt.
"""

from __future__ import annotations

import importlib.util
import os
import socket
from dataclasses import dataclass

SUPPORTED_CARLA_VERSIONS = ("0.9.13", "0.9.14", "0.9.15", "0.9.16")


@dataclass
class CarlaStatus:
    available: bool
    package_installed: bool
    server_reachable: bool
    host: str
    port: int
    version: str | None
    reason: str

    def to_dict(self) -> dict:
        return {
            "id": "carla",
            "name": "CARLA simulator",
            "available": self.available,
            "package_installed": self.package_installed,
            "server_reachable": self.server_reachable,
            "host": self.host,
            "port": self.port,
            "version": self.version,
            "supported_versions": list(SUPPORTED_CARLA_VERSIONS),
            "reason": self.reason,
            "real_vehicle_control": False,
            "notes": "Simulation-only adapter. No vehicle actuator, CAN or ECU access.",
        }


class CarlaAdapter:
    def __init__(self, host: str | None = None, port: int | None = None):
        self.host = host or os.environ.get("CARLA_HOST", "127.0.0.1")
        self.port = int(port or os.environ.get("CARLA_PORT", "2000"))
        self.client = None

    def detect(self, probe_server: bool = True) -> CarlaStatus:
        installed = importlib.util.find_spec("carla") is not None
        reachable = False
        if probe_server:
            try:
                with socket.create_connection((self.host, self.port), timeout=0.4):
                    reachable = True
            except OSError:
                reachable = False
        if not installed:
            reason = "Python package 'carla' is not installed in this environment."
        elif not reachable:
            reason = f"No CARLA server responded on {self.host}:{self.port}."
        else:
            reason = "CARLA package and server detected; call connect() to verify the version."
        return CarlaStatus(
            available=installed and reachable,
            package_installed=installed,
            server_reachable=reachable,
            host=self.host,
            port=self.port,
            version=None,
            reason=reason,
        )

    def connect(self, timeout_s: float = 5.0) -> dict:
        """Open a real connection. Raises RuntimeError when unavailable."""
        status = self.detect()
        if not status.available:
            raise RuntimeError(f"CARLA unavailable: {status.reason}")
        import carla  # noqa: WPS433 - optional dependency

        self.client = carla.Client(self.host, self.port)
        self.client.set_timeout(timeout_s)
        world = self.client.get_world()
        version = getattr(self.client, "get_client_version", lambda: "unknown")()
        status.version = str(version)
        status.reason = "Connected to a live CARLA simulation server."
        return {
            "status": status.to_dict(),
            "map": world.get_map().name,
            "simulation_only": True,
        }

    def disconnect(self) -> None:
        self.client = None
