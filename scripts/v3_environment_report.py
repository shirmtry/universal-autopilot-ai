"""Detect the local machine's capability to host the V3 simulation stack.

Produces ``reports/v3_environment_report.json`` (git-ignored) and prints a
compact summary. The result drives the CARLA hardware gate: when the host is
insufficient we keep the local simulator as the default and treat live CARLA as
BLOCKED instead of downloading gigabytes of assets.

Simulation-only tooling. Nothing here touches a real vehicle or its networks.
"""

from __future__ import annotations

import importlib.util
import json
import platform
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
OUT_PATH = REPO_ROOT / "reports" / "v3_environment_report.json"

PY_PACKAGES = (
    "carla",
    "traci",
    "sumo",
    "torch",
    "cv2",
    "numpy",
    "rclpy",
    "psycopg",
    "alembic",
    "fastapi",
)


def _run(cmd: list[str]) -> str | None:
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=25, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    text = (proc.stdout or proc.stderr or "").strip()
    return text or None


def _version(binary: str, *args: str) -> str | None:
    path = shutil.which(binary)
    if not path:
        return None
    return _run([path, *args])


def _powershell(script: str) -> str | None:
    return _run(["powershell", "-NoProfile", "-Command", script])


def _windows_hardware() -> dict:
    cpu = _powershell(
        "Get-CimInstance Win32_Processor | Select-Object -First 1 "
        "Name,NumberOfCores,NumberOfLogicalProcessors | ConvertTo-Json -Compress"
    )
    ram = _powershell(
        "[math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory/1GB,1)"
    )
    disk = _powershell(
        "Get-CimInstance Win32_LogicalDisk -Filter 'DeviceType=3' | "
        "Select-Object DeviceID,@{N='free_gb';E={[math]::Round($_.FreeSpace/1GB,1)}},"
        "@{N='total_gb';E={[math]::Round($_.Size/1GB,1)}} | ConvertTo-Json -Compress"
    )
    gpus = _powershell(
        "Get-CimInstance Win32_VideoController | "
        "Select-Object Name,@{N='vram_gb';E={[math]::Round($_.AdapterRAM/1GB,2)}},"
        "DriverVersion | ConvertTo-Json -Compress"
    )
    out: dict = {}
    if cpu:
        try:
            out["cpu"] = json.loads(cpu)
        except json.JSONDecodeError:
            out["cpu"] = {"raw": cpu}
    if ram:
        try:
            out["ram_gb"] = float(ram)
        except ValueError:
            pass
    if disk:
        try:
            parsed = json.loads(disk)
            out["disks"] = parsed if isinstance(parsed, list) else [parsed]
        except json.JSONDecodeError:
            out["disks"] = disk
    if gpus:
        try:
            parsed = json.loads(gpus)
            out["gpus"] = parsed if isinstance(parsed, list) else [parsed]
        except json.JSONDecodeError:
            out["gpus"] = gpus
    return out


def _posix_hardware() -> dict:
    out: dict = {}
    cpuinfo = Path("/proc/cpuinfo")
    if cpuinfo.exists():
        text = cpuinfo.read_text(errors="ignore")
        for line in text.splitlines():
            if line.lower().startswith("model name"):
                out["cpu"] = {"Name": line.split(":", 1)[1].strip()}
                break
        out["cpu"]["logical_processors"] = text.count("processor\t")
    meminfo = Path("/proc/meminfo")
    if meminfo.exists():
        for line in meminfo.read_text(errors="ignore").splitlines():
            if line.startswith("MemTotal:"):
                kb = float(line.split()[1])
                out["ram_gb"] = round(kb / 1024 / 1024, 1)
                break
    gpu = _run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"])
    out["gpus"] = gpu.splitlines() if gpu else []
    return out


def collect() -> dict:
    is_windows = sys.platform.startswith("win")
    hardware = _windows_hardware() if is_windows else _posix_hardware()
    packages = {name: importlib.util.find_spec(name) is not None for name in PY_PACKAGES}
    python = platform.python_version()
    gpus = hardware.get("gpus") or []
    cpu = hardware.get("cpu") or {}
    if isinstance(cpu, list):
        cpu = cpu[0] if cpu else {}
    cores = cpu.get("NumberOfCores") or cpu.get("logical_processors")
    ram = hardware.get("ram_gb")
    has_nvidia = bool(shutil.which("nvidia-smi")) and bool(_run(["nvidia-smi", "-L"]))
    vram_gb = 0.0
    for gpu in gpus if isinstance(gpus, list) else []:
        if isinstance(gpu, dict):
            vram_gb = max(vram_gb, float(gpu.get("vram_gb") or 0.0))
    return {
        "generated_by": "scripts/v3_environment_report.py",
        "platform": {
            "os": platform.system(),
            "release": platform.release(),
            "version": platform.version(),
            "machine": platform.machine(),
            "windows_build": platform.win32_ver()[1] if is_windows else None,
        },
        "hardware": {
            "cpu": cpu,
            "cores": cores,
            "ram_gb": ram,
            "gpus": gpus,
            "max_vram_gb": vram_gb,
            "disks": hardware.get("disks"),
        },
        "toolchain": {
            "python": {"version": python, "executable": sys.executable},
            "node": _version("node", "--version"),
            "npm": _version("npm", "--version"),
            "git": _version("git", "--version"),
            "docker": _version("docker", "--version"),
            "cuda_nvcc": _version("nvcc", "--version"),
            "nvidia_smi": bool(has_nvidia),
        },
        "python_packages": packages,
        "versions": {
            "carla": "not-installed",
            "sumo": "not-installed",
            "ros2": "not-installed",
        },
    }


def assess(report: dict) -> dict:
    hw = report["hardware"]
    tool = report["toolchain"]
    pkgs = report["python_packages"]
    ram = hw.get("ram_gb") or 0.0
    vram = hw.get("max_vram_gb") or 0.0
    cores = hw.get("cores") or 0
    has_nvidia = bool(tool.get("nvidia_smi"))

    # CARLA 1.0 on Unreal Engine 5.8 is far heavier than the 0.9.x line. These
    # thresholds are conservative; anything below is treated as insufficient.
    carla_gpu_ok = has_nvidia and vram >= 6.0
    carla_host_ok = ram >= 16.0 and cores >= 4 and carla_gpu_ok

    return {
        "full_carla_graphical": {
            "supported": carla_host_ok,
            "reason": (
                "Meets conservative CARLA 1.0 / UE5.8 host requirements."
                if carla_host_ok
                else f"Insufficient host: RAM {ram} GB, {cores} cores, VRAM {vram} GB, "
                f"NVIDIA GPU {'present' if has_nvidia else 'absent'}."
            ),
        },
        "carla_no_rendering": {
            "supported": carla_host_ok,
            "reason": (
                "CARLA server still requires the full host; no-rendering only skips sensor rendering."
                if not carla_host_ok
                else "Compatible host for no-rendering mode."
            ),
        },
        "carla_sensor_rendering": {
            "supported": carla_host_ok and vram >= 6.0,
            "reason": "RGB/LiDAR rendering needs a dedicated GPU with sufficient VRAM.",
        },
        "local_simulator": {
            "supported": True,
            "reason": "Deterministic pure-Python simulator runs on CPU only.",
        },
        "ai_inference": {
            "supported": bool(pkgs.get("torch")) and (has_nvidia or bool(pkgs.get("numpy"))),
            "mode": "gpu"
            if has_nvidia
            else ("cpu" if pkgs.get("torch") else "algorithmic-baseline"),
            "reason": (
                "PyTorch/CUDA present."
                if pkgs.get("torch") and has_nvidia
                else "No trained model runtime; V3 uses a clearly-labelled algorithmic baseline."
            ),
        },
        "sumo_traffic": {
            "supported": bool(pkgs.get("traci"))
            and (
                shutil.which("sumo") is not None or bool(__import__("os").environ.get("SUMO_HOME"))
            ),
            "reason": "SUMO/traCI not installed in this environment."
            if not pkgs.get("traci")
            else "SUMO toolchain detected.",
        },
    }


def main() -> int:
    report = collect()
    report["assessment"] = assess(report)
    report["hardware_gate"] = {
        "carla_live_allowed": bool(report["assessment"]["full_carla_graphical"]["supported"]),
        "decision": (
            "PROCEED with live CARLA"
            if report["assessment"]["full_carla_graphical"]["supported"]
            else "BLOCKED: do not download CARLA assets; use adapter fixtures and local simulator."
        ),
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report["assessment"], indent=2))
    print(f"\nWrote {OUT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
