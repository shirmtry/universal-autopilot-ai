"""System status, simulator availability and analytics aggregation."""

from __future__ import annotations

import ctypes
import os
import platform
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from backend.app.core.config import Settings
from backend.app.storage import repositories as repo
from backend.app.storage.database import Database
from simulation.carla_adapter import CarlaAdapter
from simulation.sumo_adapter import SumoAdapter

_CARLA_CACHE: dict = {"at": 0.0, "status": None}
SUMO_ADAPTER = SumoAdapter()
SAFETY_BOUNDARY = (
    "Simulation-only platform. It cannot control real vehicles and does not write to CAN, "
    "OBD-II, ECUs or automotive control networks. Simulator metrics are not real-world safety proof."
)


def _memory_mb() -> dict:
    try:
        if sys.platform == "win32":

            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            stat = MEMORYSTATUSEX()
            stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat))
            return {
                "total_mb": round(stat.ullTotalPhys / 1024 / 1024),
                "available_mb": round(stat.ullAvailPhys / 1024 / 1024),
            }
        with open("/proc/meminfo", encoding="utf-8") as handle:
            values = {line.split(":")[0]: int(line.split()[1]) for line in handle if ":" in line}
        return {
            "total_mb": round(values.get("MemTotal", 0) / 1024),
            "available_mb": round(values.get("MemAvailable", 0) / 1024),
        }
    except Exception:
        return {"total_mb": None, "available_mb": None}


def _gpu_info() -> dict:
    nvidia = shutil.which("nvidia-smi")
    if not nvidia:
        return {
            "cuda_available": False,
            "device": None,
            "note": "No NVIDIA CUDA GPU detected; the local simulator does not require a GPU.",
        }
    try:
        output = subprocess.run(
            [nvidia, "--query-gpu=name,memory.total", "--format=csv,noheader"],
            capture_output=True,
            text=True,
            timeout=3,
        )
        name = output.stdout.strip().splitlines()[0] if output.stdout.strip() else "unknown"
        return {
            "cuda_available": True,
            "device": name,
            "note": "CUDA GPU present; not required by the simulator.",
        }
    except Exception:
        return {
            "cuda_available": False,
            "device": None,
            "note": "nvidia-smi present but query failed.",
        }


def simulator_status(settings: Settings) -> list[dict]:
    now = time.time()
    if now - _CARLA_CACHE["at"] > 10 or _CARLA_CACHE["status"] is None:
        _CARLA_CACHE["status"] = (
            CarlaAdapter().detect(probe_server=settings.enable_carla_probe).to_dict()
        )
        _CARLA_CACHE["at"] = now
    carla = dict(_CARLA_CACHE["status"])
    carla["backend"] = "optional"
    carla["available"] = bool(carla.get("available"))
    local = {
        "id": "local",
        "name": "Local Python simulator",
        "available": True,
        "backend": "default",
        "version": "0.1.0",
        "real_vehicle_control": False,
        "reason": "Always available; deterministic 2D physics simulator with synthetic sensors.",
        "notes": "Primary backend. No CARLA, SUMO, ROS 2 or GPU required.",
    }
    sumo = SUMO_ADAPTER.detect().to_dict()
    sumo["backend"] = "optional"
    ros2 = {
        "id": "ros2",
        "name": "ROS 2 bridge",
        "available": shutil.which("ros2") is not None,
        "backend": "optional",
        "real_vehicle_control": False,
        "reason": (
            "ros2 CLI detected; a simulation-only topic bridge can be attached."
            if shutil.which("ros2")
            else "ROS 2 is not installed; simulation-only bridge unavailable."
        ),
        "notes": "No ROS 2 control topics are connected to real vehicle hardware.",
    }
    return [local, carla, sumo, ros2]


def system_status(db: Database, settings: Settings, simulation, started_at: float) -> dict:
    counts = {
        "runs": db.scalar("SELECT COUNT(*) FROM simulation_runs") or 0,
        "completed_runs": db.scalar(
            "SELECT COUNT(*) FROM simulation_runs WHERE status IN ('completed','stopped')"
        )
        or 0,
        "scenarios": db.scalar("SELECT COUNT(*) FROM scenarios") or 0,
        "vehicle_profiles": db.scalar("SELECT COUNT(*) FROM vehicle_profiles") or 0,
        "safety_events": db.scalar("SELECT COUNT(*) FROM safety_events") or 0,
        "test_reports": db.scalar("SELECT COUNT(*) FROM test_reports") or 0,
        "models": db.scalar("SELECT COUNT(*) FROM ai_models") or 0,
        "sessions": db.scalar("SELECT COUNT(*) FROM simulation_sessions") or 0,
    }
    try:
        db_size = Path(settings.db_path).stat().st_size
    except OSError:
        db_size = 0
    try:
        disk = shutil.disk_usage(str(Path(settings.reports_dir)))
    except OSError:
        disk = None
    session_status = simulation.status() if simulation else {"status": "idle"}
    return {
        "backend": {
            "status": "ok",
            "version": settings.version,
            "environment": settings.environment,
            "uptime_s": round(time.time() - started_at, 1),
            "started_at": datetime.fromtimestamp(started_at, tz=timezone.utc).isoformat(),
        },
        "database": {
            "status": "ok",
            "engine": "sqlite",
            "path": str(settings.db_path),
            "size_bytes": db_size,
            **counts,
        },
        "active_simulator": settings.default_simulator,
        "session": {
            "status": session_status.get("status"),
            "session_id": session_status.get("session_id"),
        },
        "simulators": simulator_status(settings),
        "resources": {
            "platform": platform.platform(),
            "python": platform.python_version(),
            "cpu_count": os.cpu_count(),
            "memory": _memory_mb(),
            "gpu": _gpu_info(),
            "disk_free_gb": round(disk.free / 1024**3, 1) if disk else None,
            "disk_total_gb": round(disk.total / 1024**3, 1) if disk else None,
        },
        "counts": counts,
        "safety_boundary": SAFETY_BOUNDARY,
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }


def analytics_overview(db: Database, limit: int = 500) -> dict:
    runs = repo.list_runs(db, limit=limit)
    summaries = [(run, run.get("summary") or {}) for run in runs]
    completed = [(r, s) for r, s in summaries if r["status"] == "completed"]
    aborted = [r for r, _ in summaries if r["status"] == "stopped"]
    passes = sum(1 for _, s in completed if s.get("success"))
    fails = len(completed) - passes
    scenario_agg: dict[str, dict] = {}
    for run, summary in completed:
        key = run["scenario_id"]
        entry = scenario_agg.setdefault(
            key,
            {
                "scenario_id": key,
                "scenario_name": summary.get("scenario", {}).get("scenario_name", key),
                "runs": 0,
                "pass": 0,
                "fail": 0,
                "completion_sum": 0.0,
                "collisions": 0,
                "lane_violations": 0,
                "red_light_violations": 0,
                "emergency_stops": 0,
                "latency_sum": 0.0,
                "latency_n": 0,
            },
        )
        metrics = summary.get("metrics", {}) or {}
        entry["runs"] += 1
        entry["pass" if summary.get("success") else "fail"] += 1
        entry["completion_sum"] += float(metrics.get("route_completion_pct") or 0)
        entry["collisions"] += int(metrics.get("collision_count") or 0)
        entry["lane_violations"] += int(metrics.get("lane_violation_count") or 0)
        entry["red_light_violations"] += int(metrics.get("red_light_violation_count") or 0)
        entry["emergency_stops"] += int(metrics.get("emergency_stop_events") or 0)
        if metrics.get("inference_latency_ms") is not None:
            entry["latency_sum"] += float(metrics["inference_latency_ms"])
            entry["latency_n"] += 1
    per_scenario = []
    for entry in scenario_agg.values():
        entry["avg_completion"] = round(entry.pop("completion_sum") / max(entry["runs"], 1), 2)
        entry["avg_latency_ms"] = round(
            entry.pop("latency_sum") / max(entry.pop("latency_n"), 1), 3
        )
        entry["pass_rate_pct"] = round(100.0 * entry["pass"] / max(entry["runs"], 1), 1)
        per_scenario.append(entry)
    per_scenario.sort(key=lambda e: e["scenario_id"])

    collision_total = sum(e["collisions"] for e in per_scenario)
    lane_total = sum(e["lane_violations"] for e in per_scenario)
    red_total = sum(e["red_light_violations"] for e in per_scenario)
    emergency_total = sum(e["emergency_stops"] for e in per_scenario)
    completion_values = [
        float((s.get("metrics") or {}).get("route_completion_pct") or 0) for _, s in completed
    ]
    latency_values = [
        float((s.get("metrics") or {})["inference_latency_ms"])
        for _, s in completed
        if (s.get("metrics") or {}).get("inference_latency_ms") is not None
    ]
    speed_values = [
        float((s.get("metrics") or {})["average_speed_kmh"])
        for _, s in completed
        if (s.get("metrics") or {}).get("average_speed_kmh") is not None
    ]
    by_rule = db.fetchall(
        "SELECT rule, severity, COUNT(*) AS count FROM safety_events GROUP BY rule, severity ORDER BY count DESC"
    )
    timeline = db.fetchall(
        "SELECT s.t, s.rule, s.severity, s.message, s.run_id, r.scenario_id "
        "FROM safety_events s JOIN simulation_runs r ON r.id = s.run_id "
        "ORDER BY s.id DESC LIMIT 60"
    )
    recent_runs = [
        {
            "run_id": run["id"],
            "scenario_id": run["scenario_id"],
            "scenario_name": (summary.get("scenario") or {}).get(
                "scenario_name", run["scenario_id"]
            ),
            "status": run["status"],
            "started_at": run["started_at"],
            "outcome": summary.get("outcome"),
            "success": summary.get("success"),
            "completion": (summary.get("metrics") or {}).get("route_completion_pct"),
            "collisions": (summary.get("metrics") or {}).get("collision_count"),
            "latency_ms": (summary.get("metrics") or {}).get("inference_latency_ms"),
            "seed": run["seed"],
            "profile_id": run["profile_id"],
            "perception_mode": run["perception_mode"],
        }
        for run, summary in summaries[:30]
    ]
    latency_series = [
        {
            "run_id": run["id"],
            "scenario_id": run["scenario_id"],
            "latency_ms": (summary.get("metrics") or {}).get("inference_latency_ms"),
            "completion": (summary.get("metrics") or {}).get("route_completion_pct"),
            "started_at": run["started_at"],
        }
        for run, summary in completed[:30]
        if (summary.get("metrics") or {}).get("inference_latency_ms") is not None
    ]
    return {
        "totals": {
            "runs": len(runs),
            "completed": len(completed),
            "aborted": len(aborted),
            "pass": passes,
            "fail": fails,
            "scenarios": db.scalar("SELECT COUNT(*) FROM scenarios") or 0,
            "vehicle_profiles": db.scalar("SELECT COUNT(*) FROM vehicle_profiles") or 0,
            "models": db.scalar("SELECT COUNT(*) FROM ai_models") or 0,
            "safety_events": db.scalar("SELECT COUNT(*) FROM safety_events") or 0,
            "test_reports": db.scalar("SELECT COUNT(*) FROM test_reports") or 0,
        },
        "success_rate_pct": round(100.0 * passes / len(completed), 1) if completed else 0.0,
        "averages": {
            "route_completion_pct": round(sum(completion_values) / len(completion_values), 2)
            if completion_values
            else None,
            "inference_latency_ms": round(sum(latency_values) / len(latency_values), 3)
            if latency_values
            else None,
            "average_speed_kmh": round(sum(speed_values) / len(speed_values), 1)
            if speed_values
            else None,
        },
        "safety": {
            "collisions": collision_total,
            "lane_violations": lane_total,
            "red_light_violations": red_total,
            "emergency_stops": emergency_total,
            "by_rule": by_rule,
            "timeline": timeline,
        },
        "per_scenario": per_scenario,
        "recent_runs": recent_runs,
        "latency_series": latency_series,
    }
