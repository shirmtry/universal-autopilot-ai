"""CARLA server lifecycle with an explicit hardware gate.

The manager never terminates an unrelated process: it only stops the process it
launched itself. A server is reported READY only after the RPC port accepts a
connection; the client handshake is verified separately by the connection layer.
"""

from __future__ import annotations

import importlib.util
import json
import os
import socket
import subprocess
import time
from enum import Enum
from pathlib import Path


class ServerState(str, Enum):
    NOT_INSTALLED = "NOT_INSTALLED"
    INSTALLATION_FOUND = "INSTALLATION_FOUND"
    HARDWARE_BLOCKED = "HARDWARE_BLOCKED"
    STARTING = "STARTING"
    READY = "READY"
    CONNECTED = "CONNECTED"
    RUNNING = "RUNNING"
    STOPPING = "STOPPING"
    STOPPED = "STOPPED"
    ERROR = "ERROR"


class CarlaLiveUnavailable(RuntimeError):
    """Raised when live CARLA cannot be used on this host or configuration."""


def _port_open(host: str, port: int, timeout_s: float = 0.4) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout_s):
            return True
    except OSError:
        return False


def hardware_gate(report_path: Path) -> dict:
    """Read the environment report written by ``scripts/check_carla_environment.py``."""
    override = os.environ.get("UAA_CARLA_HOST_OK", "").strip().lower() in ("1", "true", "yes")
    if not report_path.exists():
        return {
            "allowed": override,
            "source": "environment-override" if override else "missing-report",
            "reason": (
                "Explicit external CARLA host approved via UAA_CARLA_HOST_OK."
                if override
                else "No hardware report; run scripts/check_carla_environment.py first."
            ),
        }
    try:
        report = json.loads(report_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {"allowed": override, "source": "unreadable-report", "reason": str(exc)}
    gate = report.get("hardware_gate", {})
    return {
        "allowed": bool(gate.get("allowed")) or override,
        "source": "report+override" if override else "report",
        "reason": gate.get("decision") or "No gate decision recorded.",
        "level": gate.get("level"),
    }


class CarlaServerManager:
    def __init__(self, host: str, rpc_port: int, report_path: Path):
        self.host = host
        self.rpc_port = rpc_port
        self.report_path = report_path
        self.state = ServerState.NOT_INSTALLED
        self.install_path: str | None = None
        self.message = "CARLA 1.0 server not detected."
        self._process: subprocess.Popen | None = None
        self._owns_process = False

    def _detected_executable(self) -> str | None:
        explicit = os.environ.get("CARLA_SERVER_EXE", "").strip()
        if explicit and Path(explicit).is_file():
            return explicit
        home = os.environ.get("CARLA_HOME", "").strip()
        if home:
            for candidate in ("CarlaUE4.exe", "CarlaUE5.exe", "CarlaUE4.sh"):
                path = Path(home) / candidate
                if path.is_file():
                    return str(path)
        return None

    def detect(self) -> dict:
        self.install_path = self._detected_executable()
        package = importlib.util.find_spec("carla") is not None
        reachable = _port_open(self.host, self.rpc_port)
        gate = hardware_gate(self.report_path)
        if reachable:
            self.state = ServerState.READY
            self.message = f"A CARLA server is accepting RPC on {self.host}:{self.rpc_port}."
        elif not gate["allowed"]:
            self.state = ServerState.HARDWARE_BLOCKED
            self.message = gate["reason"]
        elif self.install_path is None:
            self.state = ServerState.NOT_INSTALLED
            self.message = "Hardware gate passed but no CARLA server executable was configured."
        else:
            self.state = ServerState.INSTALLATION_FOUND
            self.message = f"CARLA executable found at {self.install_path}."
        return {
            "state": self.state.value,
            "package_installed": package,
            "server_reachable": reachable,
            "install_path": self.install_path,
            "owned_process": self._owns_process,
            "hardware_gate": gate,
            "message": self.message,
        }

    def start(self, extra_args: list[str] | None = None, wait_s: float = 60.0) -> dict:
        if _port_open(self.host, self.rpc_port):
            self.state = ServerState.READY
            self.message = "Using an already running CARLA server; no process launched."
            return self.detect()
        gate = hardware_gate(self.report_path)
        if not gate["allowed"]:
            self.state = ServerState.HARDWARE_BLOCKED
            self.message = gate["reason"]
            raise CarlaLiveUnavailable(self.message)
        executable = self._detected_executable()
        if executable is None:
            self.state = ServerState.NOT_INSTALLED
            self.message = "No CARLA server executable is configured."
            raise CarlaLiveUnavailable(self.message)
        self.state = ServerState.STARTING
        self.message = "Starting the CARLA server process."
        args = [executable, *(extra_args or [])]
        self._process = subprocess.Popen(args, cwd=str(Path(executable).parent))  # noqa: S603
        self._owns_process = True
        deadline = time.time() + max(5.0, wait_s)
        while time.time() < deadline:
            if _port_open(self.host, self.rpc_port):
                self.state = ServerState.READY
                self.message = "CARLA RPC port is ready; client handshake still required."
                return self.detect()
            if self._process.poll() is not None:
                self.state = ServerState.ERROR
                self.message = f"CARLA process exited with code {self._process.returncode}."
                raise CarlaLiveUnavailable(self.message)
            time.sleep(1.0)
        self.state = ServerState.ERROR
        self.message = "Timed out waiting for the CARLA RPC port."
        raise CarlaLiveUnavailable(self.message)

    def stop(self) -> dict:
        if not self._owns_process or self._process is None:
            self.message = "No application-owned CARLA process to stop."
            return self.detect()
        self.state = ServerState.STOPPING
        self._process.terminate()
        try:
            self._process.wait(timeout=15)
        except subprocess.TimeoutExpired:
            self._process.kill()
            self._process.wait(timeout=5)
        self._owns_process = False
        self._process = None
        self.state = ServerState.STOPPED
        self.message = "Application-owned CARLA process stopped."
        return self.detect()
