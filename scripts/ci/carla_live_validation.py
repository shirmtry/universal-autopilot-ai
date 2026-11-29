"""Real CARLA live validation for an explicitly authorized GPU runner.

This is the only overnight script allowed to emit ``data_source: carla_live``.
It refuses to run unless the hardware preflight is LEVEL_A and
``CARLA_LIVE_ENABLED=true``; every unavailable dependency becomes BLOCKED rather
than a fabricated capture. The fixture scripts never call into this module.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import uuid
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.ci.common import (  # noqa: E402, I001
    OVERNIGHT_DIR,
    check,
    env_flag,
    read_json,
    sha256_file,
    summarize,
    utc_now,
    write_json,
)
from simulation.carla.config import CarlaConfig, live_enabled  # noqa: E402
from simulation.carla.control import CarlaVehicleControlAdapter, ControlCommand  # noqa: E402
from simulation.carla.lifecycle import CarlaServerManager, CarlaLiveUnavailable  # noqa: E402
from simulation.carla.session import CarlaSessionManager  # noqa: E402


def _blocked(reason: str) -> dict:
    return {
        "kind": "carla_live",
        "status": "BLOCKED",
        "reason": reason,
        "data_source": "none",
        "live_carla": False,
        "generated_at": utc_now(),
        "ai_closed_loop_status": "NOT_RUN",
        "checks": [],
        "simulation_only": False,
        "real_vehicle_control": False,
    }


def run(ticks: int = 15) -> dict:
    if not env_flag("CARLA_LIVE_ENABLED"):
        return _blocked("CARLA_LIVE_ENABLED is not true; refusing to claim live validation.")
    if not live_enabled():
        return _blocked("UAA_CARLA_LIVE is not enabled for the server library.")
    hardware = read_json(OVERNIGHT_DIR / "hardware.json")
    if hardware.get("level") != "LEVEL_A_CARLA_LIVE_READY":
        return _blocked(f"hardware preflight level is {hardware.get('level', 'UNKNOWN')}.")

    config = CarlaConfig.from_env()
    evidence_dir = OVERNIGHT_DIR / "live-evidence" / f"run-{uuid.uuid4().hex[:8]}"
    checks: list[dict] = []
    details: dict = {}
    server = CarlaServerManager(config.host, config.rpc_port, OVERNIGHT_DIR / "hardware.json")
    session = CarlaSessionManager(
        config=config, session_id=f"overnight-live-{uuid.uuid4().hex[:8]}"
    )
    started = False
    live_data = False
    try:
        server_info = server.start(wait_s=120.0)
        details["server"] = server_info
        checks.append(
            check(
                "carla_server_ready",
                server_info.get("server_reachable") is True,
                server_info.get("message"),
            )
        )
        session.start(vehicle_profile_id="veh_sedan", camera_on=True, lidar_on=True)
        started = True
        live_data = True
        control = CarlaVehicleControlAdapter(
            session.connection, session, mode="PROJECT_AI", clock=time.time
        )
        frames = []
        for _ in range(max(1, int(ticks))):
            outcome = session.tick(timeout_s=2.0)
            frames.append(outcome)
            telemetry = outcome["telemetry"]
            control.apply(
                ControlCommand(throttle=0.3, steer=0.0, issued_at=time.time(), ttl_s=2.0),
                speed_mps=telemetry.get("speed_mps"),
            )
        last = frames[-1]
        observation = last["observation"]
        details["observation"] = observation
        details["telemetry"] = last["telemetry"]
        checks.append(
            check(
                "carla_live_synchronized_frames",
                all(item["observation"]["synchronization_status"] == "COMPLETE" for item in frames),
                [item["observation"]["synchronization_status"] for item in frames],
            )
        )
        checks.append(
            check(
                "carla_live_frame_ids_match",
                observation["camera_frame"] == observation["lidar_frame"],
                {"camera": observation["camera_frame"], "lidar": observation["lidar_frame"]},
            )
        )
        camera = session.capture_camera()
        lidar = session.capture_lidar()
        if camera is not None and lidar is not None:
            evidence_dir.mkdir(parents=True, exist_ok=True)
            camera_path = session.camera.save_png(camera, evidence_dir)
            lidar_paths = session.lidar.export(lidar, evidence_dir)
            details["evidence"] = {"camera": camera_path, **lidar_paths}
            checks.append(
                check(
                    "carla_live_rgb_capture",
                    Path(camera_path).is_file() and camera["width"] > 0 and camera["height"] > 0,
                    {"width": camera["width"], "height": camera["height"]},
                )
            )
            checks.append(
                check(
                    "carla_live_lidar_capture",
                    Path(lidar_paths["ply"]).is_file() and lidar["point_count"] > 0,
                    {"points": lidar["point_count"]},
                )
            )
            checks.append(
                check(
                    "carla_live_vehicle_movement",
                    float(last["telemetry"].get("speed_mps", 0.0)) > 0.1,
                    last["telemetry"].get("speed_mps"),
                )
            )
        else:
            checks.append(
                check("carla_live_sensor_capture", False, "camera or LiDAR returned None")
            )
    except CarlaLiveUnavailable as exc:
        checks.append(check("carla_live_available", False, f"BLOCKED: {exc}"))
    except Exception as exc:  # noqa: BLE001 - report the live failure honestly
        checks.append(check("carla_live_execution", False, f"{type(exc).__name__}: {exc}"))
    finally:
        try:
            if started and session.state in ("RUNNING", "PAUSED"):
                details["session_cleanup"] = session.stop().get("cleanup")
        except Exception:  # noqa: BLE001 - teardown must not mask the result
            pass
        try:
            details["server_stop"] = server.stop()
        except Exception:  # noqa: BLE001 - the server may be external
            pass

    if not live_data:
        payload = _blocked(checks[0]["detail"] if checks else "CARLA live prerequisites failed.")
        payload["checks"] = checks
        payload["details"] = details
        return payload

    files = []
    if evidence_dir.is_dir():
        files = [
            {
                "path": str(path.relative_to(REPO_ROOT)),
                "sha256": sha256_file(path),
                "bytes": path.stat().st_size,
            }
            for path in sorted(evidence_dir.rglob("*"))
            if path.is_file()
        ]
    details["evidence_files"] = files
    status = summarize(checks) if checks else "FAIL"
    return {
        "kind": "carla_live",
        "status": status,
        "data_source": "carla_live",
        "live_carla": True,
        "generated_at": utc_now(),
        "session_id": session.session_id,
        "checks": checks,
        "details": details,
        "evidence_files": files,
        "ai_closed_loop_status": "NOT_RUN",
        "notes": [
            "Real CARLA RGB and LiDAR measurements captured on an authorized GPU runner.",
            "AI closed-loop is NOT_RUN until the project controller completes a CARLA scenario.",
        ],
        "simulation_only": True,
        "real_vehicle_control": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default="reports/overnight/carla-live-results.json")
    parser.add_argument("--ticks", type=int, default=15)
    parser.add_argument("--print", action="store_true", dest="echo")
    args = parser.parse_args()
    payload = run(ticks=args.ticks)
    write_json(args.out, payload)
    if args.echo:
        print(json.dumps(payload, indent=2, default=str))
    return 0 if payload["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
