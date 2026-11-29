"""Overnight hardware preflight and CARLA execution-level decision.

Read-only: this script never installs CARLA, never downloads assets, never
starts a server and never contacts a non-private host. It writes
``reports/overnight/hardware.json`` and exits 0 when the preflight itself ran,
regardless of whether CARLA is available.
"""

from __future__ import annotations

import argparse
import importlib.metadata
import importlib.util
import json
import os
import platform
import shutil
import socket
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.ci.common import env_flag, utc_now, write_json  # noqa: E402

LEVEL_A = "LEVEL_A_CARLA_LIVE_READY"
LEVEL_B = "LEVEL_B_LIMITED_SIMULATION"
LEVEL_C = "LEVEL_C_FIXTURE_DEVELOPMENT"


def _run(command: list[str], timeout: float = 8.0) -> str | None:
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    return result.stdout.strip()


def _cpu() -> dict:
    return {
        "processor": platform.processor() or platform.machine(),
        "logical_cores": os.cpu_count(),
    }


def _ram_gb() -> float | None:
    if sys.platform == "win32":
        try:
            import ctypes

            class MemoryStatus(ctypes.Structure):
                _fields_ = [
                    ("length", ctypes.c_ulong),
                    ("memory_load", ctypes.c_ulong),
                    ("total_phys", ctypes.c_ulonglong),
                    ("avail_phys", ctypes.c_ulonglong),
                    ("total_page_file", ctypes.c_ulonglong),
                    ("avail_page_file", ctypes.c_ulonglong),
                    ("total_virtual", ctypes.c_ulonglong),
                    ("avail_virtual", ctypes.c_ulonglong),
                    ("avail_extended_virtual", ctypes.c_ulonglong),
                ]

            status = MemoryStatus()
            status.length = ctypes.sizeof(MemoryStatus)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return round(status.total_phys / (1024**3), 1)
        except Exception:  # noqa: BLE001 - detection only
            return None
    meminfo = Path("/proc/meminfo")
    if meminfo.is_file():
        for line in meminfo.read_text(encoding="utf-8").splitlines():
            if line.startswith("MemTotal:"):
                return round(int(line.split()[1]) / (1024**2), 1)
    return None


def _disk_free_gb() -> float | None:
    try:
        return round(shutil.disk_usage(REPO_ROOT).free / (1024**3), 1)
    except OSError:
        return None


def _gpus() -> list[dict]:
    gpus: list[dict] = []
    if shutil.which("nvidia-smi"):
        output = _run(
            [
                "nvidia-smi",
                "--query-gpu=name,memory.total",
                "--format=csv,noheader,nounits",
            ]
        )
        for line in (output or "").splitlines():
            parts = [part.strip() for part in line.split(",")]
            if len(parts) >= 2 and parts[1].isdigit():
                gpus.append({"name": parts[0], "vram_gb": round(int(parts[1]) / 1024, 1)})
    if not gpus and sys.platform == "win32":
        output = _run(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                "Get-CimInstance Win32_VideoController | "
                "Select-Object Name,AdapterRAM | ConvertTo-Json -Compress",
            ],
            timeout=15,
        )
        if output:
            try:
                parsed = json.loads(output)
                items = parsed if isinstance(parsed, list) else [parsed]
                for item in items:
                    name = str(item.get("Name") or "")
                    raw = item.get("AdapterRAM") or 0
                    gpus.append(
                        {
                            "name": name,
                            "vram_gb": round(float(raw) / (1024**3), 1) if raw else None,
                        }
                    )
            except (ValueError, TypeError):
                pass
    if not gpus and sys.platform.startswith("linux"):
        output = _run(["lspci"])
        for line in (output or "").splitlines():
            if "VGA" in line or "3D controller" in line:
                gpus.append({"name": line.split(": ", 1)[-1], "vram_gb": None})
    return gpus


def _docker() -> dict:
    executable = shutil.which("docker")
    if executable is None:
        return {"available": False, "version": None}
    version = _run([executable, "version", "--format", "{{.Server.Version}}"], timeout=5)
    if not version:
        return {"available": False, "version": None}
    return {"available": True, "version": version}


def _carla_client() -> dict:
    installed = False
    try:
        installed = importlib.util.find_spec("carla") is not None
    except (ImportError, ValueError):
        installed = False
    version = None
    if installed:
        try:
            version = importlib.metadata.version("carla")
        except importlib.metadata.PackageNotFoundError:
            try:
                import carla  # type: ignore[import-not-found]

                version = str(getattr(carla, "__version__", "unknown"))
            except Exception:  # noqa: BLE001 - client import is optional
                version = "unknown"
    return {"installed": installed, "version": version}


def _carla_install() -> dict:
    candidates = []
    for key in ("CARLA_HOME", "CARLA_ROOT"):
        value = os.environ.get(key)
        if value:
            candidates.append(Path(value))
    candidates.extend(
        [
            Path("C:/CARLA"),
            Path("C:/carla"),
            Path("/opt/carla"),
            Path("/opt/carla-simulator"),
            REPO_ROOT / "simulation" / "carla_env",
        ]
    )
    found = [str(path) for path in candidates if path.exists()]
    return {"paths": found, "detected": bool(found), "server_executable": None}


def _port_open(host: str, port: int, timeout: float = 1.0) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def classify(
    *,
    client: dict,
    server_reachable: bool,
    gpus: list[dict],
    ram_gb: float | None,
    live_override: bool,
) -> tuple[str, str]:
    best_vram = max((float(gpu.get("vram_gb") or 0.0) for gpu in gpus), default=0.0)
    has_gpu = bool(gpus)
    if client["installed"] and server_reachable and (best_vram >= 4.0 or live_override):
        return LEVEL_A, "CARLA 1.0 client and a reachable local server were detected."
    if has_gpu and (best_vram >= 2.0 or server_reachable):
        return LEVEL_B, "GPU detected but no complete CARLA client/server pair is ready."
    if ram_gb is not None and ram_gb < 8.0:
        return LEVEL_C, (
            f"Host has {ram_gb} GB RAM and no usable CARLA GPU; fixture development only."
        )
    return LEVEL_C, "No CARLA client/server and no compatible GPU; fixture development only."


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default="reports/overnight/hardware.json")
    parser.add_argument("--host", default=os.environ.get("CARLA_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("CARLA_RPC_PORT", "2000")))
    parser.add_argument("--print", action="store_true", dest="echo")
    args = parser.parse_args()

    gpus = _gpus()
    client = _carla_client()
    install = _carla_install()
    server_reachable = _port_open(args.host, args.port)
    live_override = env_flag("OVERNIGHT_CARLA_READY")
    ram_gb = _ram_gb()
    level, reason = classify(
        client=client,
        server_reachable=server_reachable,
        gpus=gpus,
        ram_gb=ram_gb,
        live_override=live_override,
    )
    payload = {
        "generated_by": "scripts/ci/hardware_preflight.py",
        "generated_at": utc_now(),
        "status": "PASS",
        "level": level,
        "reason": reason,
        "carla_live_allowed": level == LEVEL_A and env_flag("CARLA_LIVE_ENABLED"),
        "carla_live_flag": env_flag("CARLA_LIVE_ENABLED"),
        "checks": {
            "cpu": _cpu(),
            "ram_gb": ram_gb,
            "disk_free_gb": _disk_free_gb(),
            "gpu": gpus,
            "gpu_vram_gb": max((float(gpu.get("vram_gb") or 0.0) for gpu in gpus), default=0.0),
            "os": {
                "platform": sys.platform,
                "release": platform.release(),
                "version": platform.version(),
                "machine": platform.machine(),
            },
            "python": sys.version.split()[0],
            "docker": _docker(),
            "carla_installation": install,
            "carla_client": client,
            "carla_server": {
                "host": args.host,
                "rpc_port": args.port,
                "reachable": server_reachable,
                "version": "unknown" if server_reachable else None,
                "client_server_compatible": None,
            },
        },
        "ci": {
            "github_actions": os.environ.get("GITHUB_ACTIONS") == "true",
            "runner_os": os.environ.get("RUNNER_OS"),
            "runner_name": os.environ.get("RUNNER_NAME"),
        },
        "policy": {
            "downloads_carla": False,
            "starts_server": False,
            "gpu_rendering": False,
            "public_network": False,
        },
        "simulation_only": True,
        "real_vehicle_control": False,
    }
    write_json(args.out, payload)
    if args.echo:
        print(json.dumps({"level": level, "reason": reason}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
