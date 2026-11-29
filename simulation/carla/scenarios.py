"""V3.1 CARLA validation scenarios (SCN_01..SCN_10), versioned.

These describe live validation runs. When no CARLA server is available the
scenarios are reported BLOCKED/SKIPPED, never PASS.
"""

from __future__ import annotations

SCENARIO_VERSION = "1.0"

SCENARIOS: tuple[dict, ...] = (
    {
        "id": "SCN_01_BASIC_SPAWN",
        "version": SCENARIO_VERSION,
        "title": "Synchronous session with one virtual ego vehicle",
        "requires_live": True,
        "sensors": [],
        "steps": [
            "connect to the server and verify client/server versions",
            "claim world settings in synchronous mode",
            "spawn one ego vehicle with role_name=hero",
        ],
        "assertions": ["ego actor exists", "synchronous_mode is true", "role_name is hero"],
    },
    {
        "id": "SCN_02_MAP_DISCOVERY",
        "version": SCENARIO_VERSION,
        "title": "Map discovery and controlled map selection",
        "requires_live": True,
        "sensors": [],
        "steps": ["query available maps", "select a small known map", "verify the active map"],
        "assertions": ["map list is non-empty", "active map matches the selection"],
    },
    {
        "id": "SCN_03_EGO_VEHICLE",
        "version": SCENARIO_VERSION,
        "title": "Ego vehicle profile mapping and telemetry",
        "requires_live": True,
        "sensors": [],
        "steps": ["resolve a profile-compatible blueprint", "spawn", "read transform and velocity"],
        "assertions": ["blueprint resolves from the live library", "telemetry has speed_kmh"],
    },
    {
        "id": "SCN_04_RGB_CAMERA",
        "version": SCENARIO_VERSION,
        "title": "Real RGB camera frames from sensor.camera.rgb",
        "requires_live": True,
        "sensors": ["camera"],
        "steps": ["attach the camera", "tick", "decode BGRA", "save a real PNG frame"],
        "assertions": ["raw_data length equals width*height*4", "PNG saved for the live frame"],
    },
    {
        "id": "SCN_05_LIDAR",
        "version": SCENARIO_VERSION,
        "title": "Real LiDAR sweeps from sensor.lidar.ray_cast",
        "requires_live": True,
        "sensors": ["lidar"],
        "steps": ["attach LiDAR", "tick", "decode float32 XYZI", "export PLY/NPZ/metadata"],
        "assertions": [
            "raw_data length is a multiple of 16",
            "point cloud labeled CARLA SIMULATED LIDAR MEASUREMENT",
        ],
    },
    {
        "id": "SCN_06_SYNCHRONIZED_FRAMES",
        "version": SCENARIO_VERSION,
        "title": "Camera and LiDAR matched by simulation frame ID",
        "requires_live": True,
        "sensors": ["camera", "lidar"],
        "steps": ["tick once", "ingest both measurements", "resolve the frame"],
        "assertions": ["camera_frame == lidar_frame == simulation_frame", "no stale substitution"],
    },
    {
        "id": "SCN_07_VEHICLE_TELEMETRY",
        "version": SCENARIO_VERSION,
        "title": "Frame-aligned ego telemetry stream",
        "requires_live": True,
        "sensors": ["camera", "lidar"],
        "steps": ["tick frames", "record telemetry per frame"],
        "assertions": ["telemetry rows carry simulation_frame", "speed is finite and non-negative"],
    },
    {
        "id": "SCN_08_CONTROL_SAFETY",
        "version": SCENARIO_VERSION,
        "title": "Session-scoped control and independent safety stop",
        "requires_live": True,
        "sensors": ["camera", "lidar"],
        "steps": [
            "run MODE A traffic-manager baseline",
            "attempt MODE B commands",
            "trigger safety",
        ],
        "assertions": [
            "commands outside a RUNNING session are refused",
            "emergency stop brakes the ego",
        ],
    },
    {
        "id": "SCN_09_EVIDENCE_EXPORT",
        "version": SCENARIO_VERSION,
        "title": "Evidence package with SHA-256 manifest",
        "requires_live": True,
        "sensors": ["camera", "lidar"],
        "steps": ["capture frames", "write synchronized frames", "sign the manifest"],
        "assertions": ["manifest verifies", "checksums match every recorded file"],
    },
    {
        "id": "SCN_10_CLEANUP",
        "version": SCENARIO_VERSION,
        "title": "Deterministic actor and sensor cleanup",
        "requires_live": True,
        "sensors": ["camera", "lidar"],
        "steps": ["stop the session", "destroy sensors and ego", "disconnect"],
        "assertions": ["no session actors remain", "client reports disconnected"],
    },
)


def scenario_specs() -> list[dict]:
    return [dict(item) for item in SCENARIOS]


def get_scenario(scenario_id: str) -> dict:
    for item in SCENARIOS:
        if item["id"] == scenario_id:
            return dict(item)
    raise KeyError(f"unknown V3.1 scenario '{scenario_id}'")
