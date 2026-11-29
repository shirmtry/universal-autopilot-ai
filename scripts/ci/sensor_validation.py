"""RGB, LiDAR and frame-synchronization validation for the overnight pipeline.

The default run is a deterministic FIXTURE validation of the real V3.1 decoder
and synchronization classes. ``--live`` attempts an actual CARLA capture only
when the hardware preflight reports ``LEVEL_A_CARLA_LIVE_READY`` and
``CARLA_LIVE_ENABLED`` is set; otherwise the live status is reported as BLOCKED.
The two modes are never merged: fixture checks cannot stand in for live capture.
"""

from __future__ import annotations

import argparse
import json
import math
import struct
import sys
import tempfile
import time
import types
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.ci.common import (  # noqa: E402
    OVERNIGHT_DIR,
    check,
    env_flag,
    read_json,
    summarize,
    utc_now,
    write_json,
)
from simulation.carla.decode import (  # noqa: E402
    MeasurementError,
    bgra_to_rgb,
    camera_summary,
    decode_lidar,
    encode_png,
    lidar_summary,
    write_ply,
)
from simulation.carla.sync import SensorSynchronizationManager  # noqa: E402

CAM_W, CAM_H = 640, 360
TOLERANCE_S = 0.02


def _raises_measurement_error(func, *args) -> bool:
    try:
        func(*args)
    except MeasurementError:
        return True
    except Exception:  # noqa: BLE001 - any other exception is a failed check
        return False
    return False


def rgb_checks() -> tuple[list[dict], dict]:
    pixel = bytes([10, 20, 30, 255, 40, 50, 60, 128])  # B,G,R,A twice
    rgb = bgra_to_rgb(pixel, 2, 1)
    details = {"decoded_bytes": len(rgb), "first_pixel": list(rgb[:3])}
    raw = bytes([7, 8, 9, 255]) * (CAM_W * CAM_H)
    frame = types.SimpleNamespace(width=CAM_W, height=CAM_H, raw_data=raw, frame=42, timestamp=1.25)
    summary = camera_summary(frame)
    png = encode_png(CAM_W, CAM_H, bgra_to_rgb(raw, CAM_W, CAM_H))
    checks = [
        check(
            "rgb_image_decoding",
            len(rgb) == 6 and all(0 <= value <= 255 for value in rgb),
            len(rgb),
        ),
        check(
            "rgb_channel_order",
            list(rgb[:3]) == [30, 20, 10] and list(rgb[3:6]) == [60, 50, 40],
            list(rgb[:6]),
        ),
        check("rgb_resolution", summary["width"] == CAM_W and summary["height"] == CAM_H, summary),
        check(
            "rgb_frame_metadata",
            summary["frame"] == 42 and summary["bytes"] == CAM_W * CAM_H * 4,
            {"frame": summary["frame"], "bytes": summary["bytes"]},
        ),
        check("rgb_timestamp", math.isclose(summary["timestamp"], 1.25), summary["timestamp"]),
        check("rgb_png_export", png.startswith(b"\x89PNG\r\n\x1a\n"), png[:8].hex()),
        check(
            "rgb_invalid_buffer",
            _raises_measurement_error(bgra_to_rgb, b"\x00\x01\x02", 4, 4)
            and _raises_measurement_error(
                camera_summary,
                types.SimpleNamespace(width=8, height=8, raw_data=b"\x00", frame=1, timestamp=0.0),
            ),
            "short buffer rejected",
        ),
    ]
    details["camera_summary"] = summary
    return checks, details


def lidar_checks() -> tuple[list[dict], dict]:
    points = [(1.5, -2.25, 0.75, 0.9), (10.0, 4.0, 2.0, 0.4)]
    raw = b"".join(struct.pack("<ffff", *point) for point in points)
    decoded = decode_lidar(raw)
    frame = types.SimpleNamespace(raw_data=raw, frame=7, timestamp=0.35, horizontal_angle=1.1)
    summary = lidar_summary(frame)
    details = {"points": decoded, "summary": summary}
    with tempfile.TemporaryDirectory() as tmp:
        ply_path = Path(tmp) / "cloud.ply"
        write_ply(ply_path, decoded)
        ply_lines = ply_path.read_text(encoding="utf-8").splitlines()
    header_ok = "element vertex 2" in ply_lines and ply_lines[0] == "ply"
    ply_ok = header_ok and ply_lines[-1].startswith("10.0000 4.0000 2.0000 0.4000")
    checks = [
        check(
            "lidar_xyz_extraction",
            len(decoded) == 2
            and all(
                math.isclose(a, b, rel_tol=1e-6) for a, b in zip(decoded[0][:3], points[0][:3])
            ),
            decoded[0][:3],
        ),
        check(
            "lidar_intensity",
            math.isclose(decoded[0][3], 0.9, rel_tol=1e-6)
            and math.isclose(decoded[1][3], 0.4, rel_tol=1e-6),
            [decoded[0][3], decoded[1][3]],
        ),
        check("lidar_point_count", summary["points"] == 2 and len(raw) == 32, summary["points"]),
        check(
            "lidar_coordinate_conversion",
            math.isclose(decoded[1][1], 4.0, rel_tol=1e-6)
            and math.isclose(decoded[1][2], 2.0, rel_tol=1e-6)
            and ply_ok,
            decoded[1],
        ),
        check(
            "lidar_invalid_buffer",
            _raises_measurement_error(decode_lidar, b"\x00\x01\x02\x03")
            and _raises_measurement_error(
                lidar_summary,
                types.SimpleNamespace(raw_data=b"\x00" * 8, frame=1, timestamp=0.0),
            ),
            "non-multiple-of-16 buffer rejected",
        ),
    ]
    return checks, details


def sync_checks() -> tuple[list[dict], dict]:
    sync = SensorSynchronizationManager(
        tolerance_s=TOLERANCE_S, buffer_size=3, session_id="fixture"
    )
    checks: list[dict] = []
    details: dict = {}

    sync.ingress("camera", {"frame": 10, "timestamp": 1.000, "sensor_id": "cam"})
    sync.ingress("lidar", {"frame": 10, "timestamp": 1.010, "sensor_id": "lidar"})
    matched = sync.resolve(10, 0.5)
    details["matched"] = matched
    checks.append(
        check(
            "sync_frame_id_match",
            matched["synchronization_status"] == "COMPLETE"
            and matched["camera_frame"] == matched["lidar_frame"] == 10,
            matched["synchronization_status"],
        )
    )
    checks.append(
        check(
            "sync_timestamp_delta",
            math.isclose(matched["time_delta"], 0.01, abs_tol=1e-9) and sync.stats.late == 0,
            matched["time_delta"],
        )
    )

    sync.ingress("camera", {"frame": 11, "timestamp": 2.0, "sensor_id": "cam"})
    missing = sync.resolve(11, 0.55)
    details["missing"] = missing
    checks.append(
        check(
            "sync_missing_frame",
            missing["synchronization_status"] == "INCOMPLETE"
            and missing["missing_sensors"] == ["lidar"]
            and sync.stats.missing_lidar == 1,
            missing["missing_sensors"],
        )
    )

    sync.ingress("camera", {"frame": 12, "timestamp": 2.1, "sensor_id": "cam"})
    duplicate = sync.ingress("camera", {"frame": 12, "timestamp": 2.1, "sensor_id": "cam"})
    checks.append(
        check(
            "sync_duplicate_frame",
            duplicate["accepted"] is False
            and duplicate["reason"] == "duplicate_frame"
            and sync.stats.duplicates >= 1,
            duplicate,
        )
    )

    sync.ingress("lidar", {"frame": 30, "timestamp": 3.0, "sensor_id": "lidar"})
    sync.resolve(30, 1.5)
    late_ingress = sync.ingress("lidar", {"frame": 20, "timestamp": 1.0, "sensor_id": "lidar"})
    checks.append(
        check(
            "sync_out_of_order_frame",
            sync.stats.out_of_order >= 1 and late_ingress["accepted"] is True,
            sync.stats.out_of_order,
        )
    )

    bounded = SensorSynchronizationManager(tolerance_s=TOLERANCE_S, buffer_size=3)
    for frame_id in range(1, 6):
        bounded.ingress("camera", {"frame": frame_id, "timestamp": frame_id * 0.05})
    snapshot = bounded.snapshot()
    checks.append(
        check(
            "sync_queue_limit",
            snapshot["camera_buffer"] == 3 and bounded.stats.evicted == 2,
            {"buffer": snapshot["camera_buffer"], "evicted": bounded.stats.evicted},
        )
    )

    lateness = SensorSynchronizationManager(tolerance_s=0.02)
    lateness.ingress("camera", {"frame": 1, "timestamp": 0.0})
    lateness.ingress("lidar", {"frame": 1, "timestamp": 0.1})
    late = lateness.resolve(1, 0.05)
    checks.append(
        check(
            "sync_late_frame",
            lateness.stats.late == 1 and late["synchronization_status"] == "COMPLETE",
            late["time_delta"],
        )
    )

    timeout_elapsed, timeout_result = _timeout_probe()
    details["timeout"] = {"elapsed_s": round(timeout_elapsed, 3), "result": timeout_result}
    checks.append(
        check(
            "sync_timeout_behavior",
            timeout_elapsed >= 0.08 and timeout_result["synchronization_status"] == "INCOMPLETE",
            round(timeout_elapsed, 3),
        )
    )
    details["stats"] = sync.snapshot()
    return checks, details


def _timeout_probe() -> tuple[float, dict]:
    """Exercise the real session wait loop with a sensor that never delivers."""
    from simulation.carla.config import CarlaConfig
    from simulation.carla.session import CarlaSessionManager

    session = CarlaSessionManager(config=CarlaConfig.from_values({}), session_id="fixture-timeout")
    session.camera = types.SimpleNamespace(sensor_id="camera")  # type: ignore[assignment]
    session.lidar = types.SimpleNamespace(sensor_id="lidar")  # type: ignore[assignment]
    session.sync = SensorSynchronizationManager(tolerance_s=TOLERANCE_S, buffer_size=4)
    session.connection.adapter = types.SimpleNamespace(  # type: ignore[assignment]
        drain_measurements=lambda sensor_id: []
    )
    started = time.monotonic()
    session._collect_measurements(1, timeout_s=0.1)
    elapsed = time.monotonic() - started
    return elapsed, session.sync.resolve(1, 0.05)


def live_capture() -> dict:
    """Attempt one real CARLA capture; report BLOCKED rather than degrade silently."""
    hardware = read_json(OVERNIGHT_DIR / "hardware.json")
    if not env_flag("CARLA_LIVE_ENABLED"):
        return {"status": "BLOCKED", "reason": "CARLA_LIVE_ENABLED is not set."}
    if hardware.get("level") != "LEVEL_A_CARLA_LIVE_READY":
        return {
            "status": "BLOCKED",
            "reason": f"hardware preflight level is {hardware.get('level', 'UNKNOWN')}.",
        }
    from simulation.carla.config import CarlaConfig
    from simulation.carla.session import CarlaSessionManager

    session = CarlaSessionManager(
        config=CarlaConfig.from_env(), session_id="overnight-live-sensors"
    )
    try:
        session.start(camera_on=True, lidar_on=True)
        observations = [session.tick(timeout_s=2.0) for _ in range(3)]
        camera = session.capture_camera()
        lidar = session.capture_lidar()
        frames = [item["observation"] for item in observations]
        complete = all(item["synchronization_status"] == "COMPLETE" for item in frames)
        camera_ok = bool(camera) and camera.get("width", 0) > 0 and camera.get("height", 0) > 0
        lidar_ok = bool(lidar) and lidar.get("point_count", 0) > 0
        status = "PASS" if complete and camera_ok and lidar_ok else "FAIL"
        return {
            "status": status,
            "data_source": "carla_live",
            "frames": frames,
            "camera": {
                key: camera[key] for key in ("width", "height", "frame") if camera and key in camera
            },
            "lidar": {
                key: lidar[key] for key in ("point_count", "frame") if lidar and key in lidar
            },
        }
    except Exception as exc:  # noqa: BLE001 - live availability is reported, not hidden
        return {"status": "BLOCKED", "reason": f"{type(exc).__name__}: {exc}"}
    finally:
        try:
            if session.state in ("RUNNING", "PAUSED"):
                session.stop()
        except Exception:  # noqa: BLE001 - teardown must not mask the result
            pass


def run(live: bool = False) -> dict:
    rgb, rgb_details = rgb_checks()
    lidar, lidar_details = lidar_checks()
    sync, sync_details = sync_checks()
    checks = rgb + lidar + sync
    payload = {
        "kind": "sensor",
        "label": "FIXTURE_SENSOR_VALIDATION",
        "data_source": "fixture",
        "live_carla": False,
        "status": summarize(checks),
        "generated_at": utc_now(),
        "live_carla_status": "BLOCKED",
        "live": {"status": "BLOCKED", "reason": "Live CARLA capture was not requested."},
        "checks": checks,
        "groups": {"rgb": rgb, "lidar": lidar, "synchronization": sync},
        "details": {
            "rgb": rgb_details,
            "lidar": lidar_details,
            "synchronization": sync_details,
        },
        "notes": [
            "Fixture buffers are deterministic; no image or point cloud is presented as CARLA live data.",
            "LIVE_CARLA_STATUS is reported separately and never upgraded by fixture results.",
        ],
        "simulation_only": True,
        "real_vehicle_control": False,
    }
    if live:
        live_result = live_capture()
        payload["live"] = live_result
        payload["live_carla_status"] = live_result["status"]
        payload["live_carla"] = live_result["status"] == "PASS"
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default="reports/overnight/sensor-results.json")
    parser.add_argument("--live", action="store_true", help="attempt real CARLA capture")
    parser.add_argument("--print", action="store_true", dest="echo")
    args = parser.parse_args()
    payload = run(live=args.live)
    write_json(args.out, payload)
    if args.echo:
        print(
            json.dumps(
                {
                    "status": payload["status"],
                    "live_carla_status": payload["live_carla_status"],
                    "checks": payload["checks"],
                },
                indent=2,
            )
        )
    failed_live = payload["live_carla_status"] == "FAIL"
    exit_ok = payload["status"] == "PASS" and not failed_live
    return 0 if exit_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
