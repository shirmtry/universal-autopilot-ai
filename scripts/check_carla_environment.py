"""Detect CARLA 1.0 host readiness and write the V3.1 hardware gate.

Produces ``reports/v3_1/environment-report.json`` (git-ignored). The gate has
three levels:

* LEVEL_A_FULL_LIVE      — host meets CARLA 1.0 / UE5 recommendations and an
                           installation may proceed there.
* LEVEL_B_LIMITED_LIVE   — a compatible CARLA server is already reachable and
                           explicitly configured; only that server may be used.
* LEVEL_C_FIXTURE_DEV    — insufficient host: complete software integration and
                           fixture tests only; live CARLA stays BLOCKED.

No paid infrastructure is provisioned and no ports are exposed by this script.
"""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import socket
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from scripts.v3_environment_report import assess, collect  # noqa: E402

OUT_PATH = REPO_ROOT / "reports" / "v3_1" / "environment-report.json"
CARLA_PORTS = (2000, 2001, 2002)


def _port_open(host: str, port: int, timeout_s: float = 0.4) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout_s):
            return True
    except OSError:
        return False


def _carla_details(report: dict) -> dict:
    host = os.environ.get("CARLA_HOST", "127.0.0.1")
    rpc_port = int(os.environ.get("CARLA_RPC_PORT", "2000"))
    executable = None
    for key in ("CARLA_SERVER_EXE", "CARLA_HOME"):
        value = os.environ.get(key, "").strip()
        if not value:
            continue
        path = Path(value)
        if key == "CARLA_SERVER_EXE" and path.is_file():
            executable = str(path)
        elif key == "CARLA_HOME" and path.is_dir():
            for candidate in ("CarlaUE5.exe", "CarlaUE4.exe", "CarlaUE4.sh"):
                if (path / candidate).is_file():
                    executable = str(path / candidate)
                    break
    package = importlib.util.find_spec("carla") is not None
    ports = {port: _port_open(host, port) for port in CARLA_PORTS}
    docker = shutil.which("docker") is not None
    docker_version = None
    if docker:
        try:
            proc = subprocess.run(
                ["docker", "--version"], capture_output=True, text=True, timeout=10, check=False
            )
            docker_version = (proc.stdout or "").strip() or None
        except (OSError, subprocess.SubprocessError):
            docker_version = None
    return {
        "target": "CARLA 1.0 (Unreal Engine 5.8)",
        "package_installed": package,
        "server_executable": executable,
        "host": host,
        "rpc_port": rpc_port,
        "ports": ports,
        "server_reachable": ports.get(rpc_port, False),
        "docker": {"available": docker, "version": docker_version},
        "python": {
            "version": report["toolchain"]["python"]["version"],
            "executable": report["toolchain"]["python"]["executable"],
        },
        "gpu_driver": report["hardware"].get("gpus"),
        "cuda_nvcc": report["toolchain"].get("cuda_nvcc"),
        "network_exposed": False,
        "note": "Probe is read-only; it never downloads or starts CARLA.",
    }


def decide(report: dict, carla: dict) -> dict:
    full = bool(report["assessment"]["full_carla_graphical"]["supported"])
    reachable = bool(carla["server_reachable"])
    if full:
        level = "LEVEL_A_FULL_LIVE"
        allowed = True
        decision = "PROCEED with a local CARLA 1.0/UE5 installation and live sensors."
    elif reachable:
        level = "LEVEL_B_LIMITED_LIVE"
        allowed = True
        decision = (
            "Use only the explicitly approved reachable CARLA server; do not install assets here."
        )
    else:
        level = "LEVEL_C_FIXTURE_DEV"
        allowed = False
        decision = (
            "BLOCKED: host is insufficient and no compatible server is reachable. "
            "Implement the full software integration, run fixture tests, and mark live "
            "execution BLOCKED."
        )
    return {"allowed": allowed, "level": level, "decision": decision}


def main() -> int:
    report = collect()
    report["assessment"] = assess(report)
    carla = _carla_details(report)
    gate = decide(report, carla)
    report["carla"] = carla
    report["hardware_gate"] = {"carla_live_allowed": gate["allowed"], **gate}
    report["generated_by"] = "scripts/check_carla_environment.py"
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({"hardware_gate": gate, "carla": carla}, indent=2))
    print(f"\nWrote {OUT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
