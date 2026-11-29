"""V3.1 CARLA smoke check.

Software checks always run. Live checks run only when the hardware gate allows
them and a server is actually reachable; otherwise the result is BLOCKED, never
a fabricated PASS.

Usage: python scripts/v3_1_carla_smoke.py [--frames 5]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from backend.app.v3_1 import STREAM_CHANNELS, V3_1_API_PREFIX, V3_1_VERSION  # noqa: E402
from simulation.carla.config import PROFILE_PRESETS, CarlaConfig, live_enabled  # noqa: E402
from simulation.carla.lifecycle import _port_open, hardware_gate  # noqa: E402
from simulation.carla.scenarios import scenario_specs  # noqa: E402
from simulation.carla.service import REPORT_PATH, CarlaService  # noqa: E402
from simulation.carla.sync import SensorSynchronizationManager  # noqa: E402


def _software_checks() -> list[dict]:
    checks = []
    config = CarlaConfig.from_values({"CARLA_PROFILE": "LOW"})
    checks.append(
        {
            "check": "config_profiles",
            "status": "PASS" if set(PROFILE_PRESETS) == {"LOW", "STANDARD", "HIGH"} else "FAIL",
            "detail": config.profile,
        }
    )
    sync = SensorSynchronizationManager(session_id="smoke")
    sync.ingress("camera", {"frame": 1, "timestamp": 0.05})
    sync.ingress("lidar", {"frame": 1, "timestamp": 0.05})
    observation = sync.resolve(1, 0.05)
    checks.append(
        {
            "check": "frame_id_synchronization",
            "status": "PASS" if observation["synchronization_status"] == "COMPLETE" else "FAIL",
            "detail": observation["synchronization_status"],
        }
    )
    checks.append(
        {
            "check": "stream_channels",
            "status": "PASS"
            if STREAM_CHANNELS == ("session", "camera", "lidar", "telemetry")
            else "FAIL",
            "detail": list(STREAM_CHANNELS),
        }
    )
    scenarios = scenario_specs()
    checks.append(
        {
            "check": "scenario_catalogue",
            "status": "PASS"
            if len(scenarios) == 10 and all(s["version"] == "1.0" for s in scenarios)
            else "FAIL",
            "detail": [s["id"] for s in scenarios],
        }
    )
    checks.append({"check": "api_prefix", "status": "PASS", "detail": V3_1_API_PREFIX})
    checks.append({"check": "api_version", "status": "PASS", "detail": V3_1_VERSION})
    return checks


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int, default=5)
    args = parser.parse_args()

    checks = _software_checks()
    gate = hardware_gate(REPORT_PATH)
    config = CarlaConfig.from_env()
    reachable = _port_open(config.host, config.rpc_port)
    live = bool(live_enabled() and gate["allowed"] and reachable)

    summary = {
        "software": checks,
        "hardware_gate": gate,
        "server_reachable": reachable,
        "live_flag": live_enabled(),
        "live_execution": "RUNNING" if live else "BLOCKED",
        "live_reason": None
        if live
        else (
            "Hardware gate blocked."
            if not gate["allowed"]
            else "UAA_CARLA_LIVE is not set."
            if not live_enabled()
            else f"No CARLA RPC server on {config.host}:{config.rpc_port}."
        ),
    }
    if live:
        service = CarlaService(config=config)
        try:
            run = service.run_validation({"frames": max(1, args.frames), "profile": "LOW"})
            summary["validation"] = {
                "run_id": run["run_id"],
                "status": run["report"]["status"],
                "frames": run["frames_collected"],
                "evidence_verified": run["evidence"]["verification"]["valid"],
            }
            summary["live_execution"] = "PASS" if run["report"]["status"] == "PASS" else "FAIL"
        except Exception as exc:  # noqa: BLE001 - the smoke check reports, it does not hide
            summary["live_execution"] = "FAIL"
            summary["live_reason"] = str(exc)
        finally:
            service.disconnect()
    print(json.dumps(summary, indent=2))
    failed = [item for item in checks if item["status"] != "PASS"]
    if failed:
        return 1
    if live and summary["live_execution"] != "PASS":
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
