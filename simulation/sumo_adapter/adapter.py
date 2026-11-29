"""Optional SUMO traffic adapter (simulation-only).

The adapter detects SUMO/traCI, can load a traffic fixture offline, and exposes a
guarded live ``connect`` path. A CARLA/SUMO co-simulation bridge is deliberately
*not* claimed: ``co_simulation_status`` reports it as unsupported until both
versions and the coupling interface are validated on a compatible host.
"""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
from dataclasses import dataclass
from pathlib import Path

SUMO_BINARY_ENV = "SUMO_HOME"


@dataclass
class SumoStatus:
    available: bool
    package_installed: bool
    binary_found: bool
    sumo_home: str | None
    reason: str

    def to_dict(self) -> dict:
        return {
            "id": "sumo",
            "name": "SUMO traffic simulator",
            "available": self.available,
            "package_installed": self.package_installed,
            "binary_found": self.binary_found,
            "sumo_home": self.sumo_home,
            "reason": self.reason,
            "real_vehicle_control": False,
            "notes": "Optional traffic-flow source. The local simulator remains the default backend.",
        }


class SumoAdapter:
    def detect(self) -> SumoStatus:
        installed = importlib.util.find_spec("traci") is not None
        home = os.environ.get(SUMO_BINARY_ENV)
        binary = shutil.which("sumo") is not None
        available = installed and (binary or bool(home))
        if available:
            reason = "SUMO/traci detected. Traffic-flow import is available."
        elif not installed:
            reason = "Python package 'traci' is not installed."
        else:
            reason = "SUMO_HOME is not configured and no 'sumo' binary is on PATH."
        return SumoStatus(available, installed, binary, home, reason)

    def load_flow(self, path: str) -> dict:
        status = self.detect()
        if not status.available:
            raise RuntimeError(f"SUMO unavailable: {status.reason}")
        if not os.path.exists(path):
            raise FileNotFoundError(path)
        return {"source": path, "loaded": True, "simulation_only": True}

    # ------------------------------------------------------------------ V3
    def status(self) -> dict:
        payload = self.detect().to_dict()
        payload.update(
            {
                "co_simulation_supported": False,
                "traffic_fixtures": True,
                "simulation_only": True,
            }
        )
        return payload

    def connect(self, timeout_s: float = 10.0) -> dict:
        """Open a real traCI connection when SUMO is actually available."""
        status = self.detect()
        if not status.available:
            raise RuntimeError(f"SUMO unavailable: {status.reason}")
        import traci  # noqa: WPS433 - optional dependency

        try:
            traci.start(["sumo", "-c", "resources/sumo.sumocfg"], wait=False)
        except Exception as exc:  # noqa: BLE001 - external process boundary
            raise RuntimeError(f"SUMO connection failed: {exc}") from exc
        return {
            "connected": True,
            "timeout_s": timeout_s,
            "version": getattr(traci, "__version__", "unknown"),
            "simulation_only": True,
        }

    def load_traffic_fixture(self, path: str | Path) -> dict:
        """Load a traffic fixture (JSON) without requiring a live SUMO install."""
        fixture_path = Path(path)
        if not fixture_path.exists():
            raise FileNotFoundError(str(fixture_path))
        payload = json.loads(fixture_path.read_text(encoding="utf-8"))
        return self.traffic_state(payload)

    def traffic_state(self, fixture: dict) -> dict:
        vehicles = []
        for vehicle in fixture.get("vehicles", []):
            vehicles.append(
                {
                    "id": str(vehicle.get("id", "veh")),
                    "x": float(vehicle.get("x", 0.0)),
                    "y": float(vehicle.get("y", 0.0)),
                    "speed_mps": float(vehicle.get("speed_mps", 0.0)),
                    "angle_deg": float(vehicle.get("angle_deg", 0.0)),
                }
            )
        lights = [
            {"id": str(light.get("id", "tls")), "state": str(light.get("state", "unknown"))}
            for light in fixture.get("traffic_lights", [])
        ]
        pedestrians = [
            {
                "id": str(ped.get("id", "ped")),
                "x": float(ped.get("x", 0.0)),
                "y": float(ped.get("y", 0.0)),
            }
            for ped in fixture.get("pedestrians", [])
        ]
        return {
            "source": "sumo_fixture",
            "clock": {
                "step": int(fixture.get("step", 0)),
                "time_s": float(fixture.get("time_s", 0.0)),
            },
            "vehicles": vehicles,
            "traffic_lights": lights,
            "pedestrians": pedestrians,
            "statistics": {
                "vehicles": len(vehicles),
                "traffic_lights": len(lights),
                "pedestrians": len(pedestrians),
            },
            "simulation_only": True,
        }

    def co_simulation_status(
        self, *, carla_version: str | None = None, sumo_version: str | None = None
    ) -> dict:
        return {
            "carla_version": carla_version,
            "sumo_version": sumo_version,
            "supported": False,
            "reason": (
                "No validated CARLA/SUMO co-simulation coupling is implemented. Each simulator "
                "runs independently; coordinate systems, clocks and vehicle mapping must be "
                "verified on a compatible host before claiming a bridge."
            ),
            "real_vehicle_control": False,
        }
