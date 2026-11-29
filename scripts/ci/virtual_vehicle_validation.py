"""Deterministic FIXTURE virtual-vehicle validation using the V3.1 session stack.

This script drives the real session, vehicle, sensor, control and safety classes
against the same fake CARLA harness used by the unit tests. It is explicitly
labelled ``FIXTURE_VIRTUAL_VEHICLE_TEST`` and can never be reported as an actual
CARLA vehicle or a live run. Live execution lives behind the GPU runner gate.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import sys
import time
import types
import uuid
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.ci.common import check, summarize, utc_now, write_json  # noqa: E402
from simulation.carla.config import CarlaConfig  # noqa: E402
from simulation.carla.control import CarlaVehicleControlAdapter, ControlCommand  # noqa: E402
from simulation.carla.safety_bridge import CarlaSafetyBridge  # noqa: E402
from simulation.carla.session import CarlaSessionManager  # noqa: E402

HARNESS_PATH = REPO_ROOT / "backend" / "tests" / "test_carla_v3_1.py"
LABEL = "FIXTURE_VIRTUAL_VEHICLE_TEST"


def _load_harness():
    spec = importlib.util.spec_from_file_location("carla_fixture_harness", HARNESS_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load fixture harness at {HARNESS_PATH}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _config() -> CarlaConfig:
    values = {
        "CARLA_HOST": "127.0.0.1",
        "CARLA_RPC_PORT": "2000",
        "CARLA_TIMEOUT": "2.0",
        "CARLA_VERSION": "1.0",
        "CARLA_FIXED_DELTA": "0.05",
        "CARLA_MAP": "Town01",
        "CARLA_RENDER_MODE": "normal",
        "CARLA_PROFILE": "LOW",
    }
    return CarlaConfig.from_values(values)


def run() -> dict:
    harness = _load_harness()
    client = harness.FakeClient("127.0.0.1", 2000, server_version="1.0.0")
    fake_module = types.SimpleNamespace(
        Client=lambda host, port: client,
        Transform=harness.FakeTransform,
        Location=harness.FakeLocation,
        Rotation=harness.FakeRotation,
        WeatherParameters=lambda **kwargs: kwargs,
        VehicleControl=harness.FakeVehicleControl,
    )
    checks: list[dict] = []
    details: dict = {}
    session = CarlaSessionManager(
        config=_config(), session_id=f"overnight-fixture-{uuid.uuid4().hex[:8]}"
    )
    control = None
    try:
        with (
            mock.patch.dict(sys.modules, {"carla": fake_module}),
            mock.patch("importlib.util.find_spec", harness._fake_spec),
            mock.patch(
                "simulation.carla_adapter.adapter.socket.create_connection", harness._fake_socket
            ),
            mock.patch("simulation.carla.lifecycle.socket.create_connection", harness._fake_socket),
            mock.patch.dict(
                os.environ,
                {"UAA_CARLA_LIVE": "1", "UAA_CARLA_HOST_OK": "true"},
            ),
        ):
            started = session.start(
                vehicle_profile_id="veh_sedan", spawn_index=1, camera_on=True, lidar_on=True
            )
            checks.append(check("session_running", started["state"] == "RUNNING", started["state"]))
            vehicle = session.vehicle.describe() if session.vehicle else {}
            details["vehicle"] = vehicle
            checks.append(
                check(
                    "vehicle_profile",
                    vehicle.get("vehicle_profile", {}).get("id") == "veh_sedan",
                    vehicle.get("vehicle_profile", {}).get("id"),
                )
            )
            checks.append(
                check(
                    "actor_lifecycle", vehicle.get("actor_id") is not None, vehicle.get("actor_id")
                )
            )
            checks.append(
                check(
                    "role_name_hero", vehicle.get("role_name") == "hero", vehicle.get("role_name")
                )
            )
            checks.append(
                check("spawn_index", vehicle.get("spawn_index") == 1, vehicle.get("spawn_index"))
            )

            frames = []
            for _ in range(3):
                outcome = session.tick(timeout_s=1.0)
                frames.append(outcome)
                if outcome["observation"]["synchronization_status"] != "COMPLETE":
                    break
            synchronized = all(
                item["observation"]["synchronization_status"] == "COMPLETE" for item in frames
            )
            checks.append(check("synchronized_frames", synchronized, len(frames)))
            if frames:
                last = frames[-1]
                details["observation"] = last["observation"]
                details["telemetry"] = last["telemetry"]
                checks.append(
                    check(
                        "camera_frame_matches",
                        last["observation"]["camera_frame"] == last["observation"]["lidar_frame"],
                        last["observation"]["camera_frame"],
                    )
                )
                checks.append(
                    check(
                        "simulated_transform",
                        abs(float(last["telemetry"].get("speed_mps", 0.0)) - 5.0) < 1e-6,
                        last["telemetry"].get("speed_mps"),
                    )
                )
                checks.append(
                    check(
                        "virtual_telemetry",
                        last["telemetry"].get("simulation_only") is True,
                        last["telemetry"].get("simulation_only"),
                    )
                )
            camera = session.latest_camera()
            lidar = session.latest_lidar()
            details["camera"] = camera
            details["lidar"] = lidar
            checks.append(
                check(
                    "camera_metadata",
                    bool(camera) and camera.get("width") == 640 and camera.get("height") == 360,
                    None if not camera else f"{camera.get('width')}x{camera.get('height')}",
                )
            )
            checks.append(
                check(
                    "lidar_points",
                    bool(lidar) and lidar.get("point_count", 0) > 0,
                    None if not lidar else lidar.get("point_count"),
                )
            )

            control = CarlaVehicleControlAdapter(
                session.connection, session, mode="PROJECT_AI", clock=time.time
            )
            accepted = control.apply(ControlCommand(throttle=0.3, steer=0.0))
            checks.append(check("control_accepted", accepted.get("accepted") is True, accepted))
            actor = session.connection.adapter._find_actor(session.vehicle.actor_id)
            checks.append(
                check(
                    "control_reaches_virtual_actor",
                    bool(actor.controls) and abs(float(actor.controls[-1].throttle) - 0.3) < 1e-6,
                    None if not actor.controls else actor.controls[-1].throttle,
                )
            )
            expired = control.apply(
                ControlCommand(throttle=0.2, issued_at=time.time() - 10.0, ttl_s=0.5)
            )
            checks.append(
                check(
                    "command_expiry",
                    expired.get("accepted") is False
                    and "command_expired" in str(expired.get("reason")),
                    expired.get("reason"),
                )
            )
            profile = session.vehicle.profile
            too_fast = control.apply(
                ControlCommand(throttle=0.5), speed_mps=profile.max_speed_mps * 2.0
            )
            checks.append(
                check(
                    "speed_limit",
                    too_fast.get("accepted") is False
                    and "speed_limit_exceeded" in str(too_fast.get("reason")),
                    too_fast.get("reason"),
                )
            )
            session.pause()
            paused = control.apply(ControlCommand(throttle=0.1))
            checks.append(
                check(
                    "session_boundary",
                    paused.get("accepted") is False
                    and "session_paused" in str(paused.get("reason")),
                    paused.get("reason"),
                )
            )
            session.resume()

            safety = CarlaSafetyBridge(session, control=control)
            session.collisions = 1
            collision = safety.evaluate(None, control.status())
            checks.append(
                check(
                    "safety_collision_stop",
                    collision["action"] == "STOP"
                    and any(item["code"] == "COLLISION" for item in collision["triggers"]),
                    collision["action"],
                )
            )
            forced = safety.evaluate(None, control.status(), emergency=True)
            enforced = safety.enforce(forced)
            checks.append(
                check(
                    "emergency_simulation_stop",
                    forced["action"] == "STOP"
                    and enforced.get("applied") is True
                    and control.status()["emergency_latched"] is True,
                    enforced,
                )
            )
            after_stop = control.apply(ControlCommand(throttle=0.1))
            checks.append(
                check(
                    "emergency_latch_blocks_control",
                    after_stop.get("accepted") is False,
                    after_stop.get("reason"),
                )
            )

            stopped = session.stop()
            details["cleanup"] = stopped.get("cleanup")
            checks.append(check("session_stopped", stopped["state"] == "STOPPED", stopped["state"]))
            checks.append(
                check(
                    "cleanup",
                    stopped.get("cleanup", {}).get("sensors") == 2
                    and stopped.get("cleanup", {}).get("actors") == 1,
                    stopped.get("cleanup"),
                )
            )
            after_session = control.apply(ControlCommand(throttle=0.1))
            checks.append(
                check(
                    "post_stop_control_rejected",
                    after_session.get("accepted") is False,
                    after_session.get("reason"),
                )
            )
    except Exception as exc:  # noqa: BLE001 - the report must show the failure
        checks.append(check("fixture_run", False, f"{type(exc).__name__}: {exc}"))
    finally:
        try:
            if session.state in ("RUNNING", "PAUSED"):
                session.stop()
        except Exception:  # noqa: BLE001 - teardown must not mask results
            pass

    status = summarize(checks) if checks else "FAIL"
    return {
        "kind": "simulation",
        "label": LABEL,
        "data_source": "fixture",
        "live_carla": False,
        "status": status,
        "generated_at": utc_now(),
        "session_id": session.session_id,
        "checks": checks,
        "details": details,
        "notes": [
            "Drives the real V3.1 session/vehicle/control/safety classes against a fake CARLA module.",
            "Never reported as an actual CARLA vehicle, live sensor capture or autonomous driving result.",
        ],
        "simulation_only": True,
        "real_vehicle_control": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default="reports/overnight/simulation-results.json")
    parser.add_argument("--print", action="store_true", dest="echo")
    args = parser.parse_args()
    payload = run()
    write_json(args.out, payload)
    if args.echo:
        print(json.dumps({"status": payload["status"], "checks": payload["checks"]}, indent=2))
    return 0 if payload["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
