"""Optional SUMO adapter (traffic-flow scenarios only, simulation-only)."""

from __future__ import annotations

import importlib.util
import os
import shutil
from dataclasses import dataclass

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
