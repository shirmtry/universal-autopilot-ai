"""AI planner/controller/safety contract validation for the overnight pipeline.

Everything here runs against the deterministic local simulator and fixture
objects. No detection, accuracy or closed-loop claim is produced: model weights
are inventoried (``MODEL_NOT_INSTALLED`` when absent) and ``AI_CLOSED_LOOP_PASS``
is reserved for a real CARLA live scenario run by the project controller.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
import types
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from pydantic import ValidationError  # noqa: E402

from backend.app.control.controller import VehicleController  # noqa: E402
from backend.app.safety.monitor import SafetyMonitor  # noqa: E402
from backend.app.simulator.runtime import Overrides, runtime_from_ids  # noqa: E402
from backend.app.v3_1.schemas import SessionStartRequest, ValidationRequest  # noqa: E402
from scripts.ci.common import check, summarize, utc_now, write_json  # noqa: E402
from simulation.carla.control import CarlaVehicleControlAdapter, ControlCommand  # noqa: E402
from simulation.carla.lifecycle import CarlaLiveUnavailable  # noqa: E402
from simulation.local_simulator.geometry import project_point_to_polyline, wrap_angle  # noqa: E402
from simulation.local_simulator.maps import load_map  # noqa: E402
from simulation.local_simulator.profiles import load_profile  # noqa: E402
from simulation.local_simulator.scenarios import load_scenario  # noqa: E402

MODEL_ID = "model_stack_baseline_v1"
WEIGHT_SUFFIXES = (".pt", ".pth", ".onnx", ".safetensors", ".ckpt", ".h5", ".engine")


def _schema_checks() -> list[dict]:
    default = SessionStartRequest()
    invalid = []
    for payload in (
        {"control_mode": "MANUAL"},
        {"spawn_index": -1},
        {"profile": "ULTRA"},
    ):
        try:
            SessionStartRequest(**payload)
        except ValidationError:
            invalid.append(True)
        else:
            invalid.append(False)
    try:
        ValidationRequest(frames=0)
    except ValidationError:
        frames_zero_rejected = True
    else:
        frames_zero_rejected = False
    return [
        check(
            "ai_input_schema_defaults",
            default.vehicle_profile_id == "veh_sedan"
            and default.control_mode == "TRAFFIC_MANAGER"
            and default.camera is True
            and default.lidar is True,
            default.model_dump(),
        ),
        check("ai_input_schema_rejects_invalid", all(invalid), invalid),
        check("ai_input_schema_bounds", frames_zero_rejected, frames_zero_rejected),
    ]


def _coordinate_checks() -> list[dict]:
    projection = project_point_to_polyline((5.0, 2.0), [(0.0, 0.0), (10.0, 0.0)])
    wrapped = wrap_angle(3.0 * math.pi)
    return [
        check(
            "ai_coordinate_projection",
            math.isclose(projection["distance"], 2.0)
            and math.isclose(projection["s"], 5.0)
            and projection["segment"] == 0,
            projection,
        ),
        check(
            "ai_coordinate_heading_wrap",
            abs(wrapped) <= math.pi + 1e-9 and math.isclose(abs(wrapped), math.pi, abs_tol=1e-6),
            wrapped,
        ),
    ]


def _runtime_checks() -> tuple[list[dict], dict]:
    scenario = load_scenario("scn_urban_straight")
    runtime = runtime_from_ids(
        scenario=scenario,
        profile_id=scenario["vehicle_profile"],
        model_id=MODEL_ID,
        overrides=Overrides(seed=5),
    )
    runtime.set_ids("overnight-ai-fixture", None)
    frames = [runtime.tick() for _ in range(5)]
    frame = frames[-1]
    plan = frame["planning"]
    control = frame["control"]
    speed = float(frame["ego"]["speed_mps"])
    return [
        check(
            "ai_planner_output",
            isinstance(plan, dict)
            and isinstance(plan.get("target_speed_mps"), (int, float))
            and plan["target_speed_mps"] >= 0.0
            and len(plan.get("target_point", [])) == 2
            and isinstance(plan.get("reason"), str)
            and isinstance(plan.get("hazards"), list),
            {
                "target_speed_mps": plan.get("target_speed_mps"),
                "reason": plan.get("reason"),
                "lane_id": plan.get("lane_id"),
            },
        ),
        check(
            "ai_controller_output",
            isinstance(control, dict)
            and 0.0 <= float(control.get("throttle", -1)) <= 1.0
            and 0.0 <= float(control.get("brake", -1)) <= 1.0
            and not (float(control.get("throttle", 0)) > 0 and float(control.get("brake", 0)) > 0),
            control,
        ),
        check(
            "ai_pipeline_telemetry",
            frame["tick"] >= 5
            and frame["perception"]["mode"] in ("ground_truth", "demo_perception")
            and math.isfinite(speed),
            {
                "tick": frame["tick"],
                "perception_mode": frame["perception"]["mode"],
                "speed_mps": speed,
            },
        ),
    ], {"planning": plan, "control": control, "perception_mode": frame["perception"]["mode"]}


def _adapter_checks() -> list[dict]:
    profile = load_profile("veh_sedan")
    session = types.SimpleNamespace(
        state="RUNNING",
        session_id="fixture",
        vehicle=types.SimpleNamespace(actor_id=1, profile=profile),
    )
    adapter = CarlaVehicleControlAdapter(None, session, mode="PROJECT_AI", clock=time.time)
    valid = adapter.validate(ControlCommand(throttle=0.4, steer=0.1), speed_mps=10.0)
    out_of_range = adapter.validate(ControlCommand(throttle=1.5))
    conflicting = adapter.validate(ControlCommand(throttle=0.2, brake=0.2))
    expired = adapter.validate(ControlCommand(throttle=0.2, issued_at=time.time() - 10.0))
    baseline = CarlaVehicleControlAdapter(None, session, mode="TRAFFIC_MANAGER")
    baseline_issue = baseline.validate(ControlCommand(throttle=0.2, source="project_ai"))
    over_speed = adapter.validate(ControlCommand(throttle=0.5), speed_mps=profile.max_speed_mps * 2)

    idle = CarlaVehicleControlAdapter(
        None, types.SimpleNamespace(state="IDLE", vehicle=None), mode="PROJECT_AI"
    )
    idle_raises = False
    try:
        idle.validate_session()
    except CarlaLiveUnavailable:
        idle_raises = True
    session_ok = False
    try:
        adapter.validate_session()
        session_ok = True
    except CarlaLiveUnavailable:
        session_ok = False

    return [
        check("ai_control_adapter_accepts_valid", valid == [], valid),
        check(
            "ai_control_adapter_bounds",
            any("outside" in issue for issue in out_of_range)
            and any("mutually exclusive" in issue for issue in conflicting),
            out_of_range + conflicting,
        ),
        check(
            "ai_command_expiry",
            any("command_expired" in issue for issue in expired)
            and ControlCommand(issued_at=time.time() - 10.0).expired() is True,
            expired,
        ),
        check(
            "ai_baseline_mode_rejects_project_ai",
            "traffic_manager_baseline_active" in baseline_issue,
            baseline_issue,
        ),
        check(
            "ai_control_adapter_speed_limit",
            "speed_limit_exceeded" in over_speed,
            over_speed,
        ),
        check(
            "ai_session_validation",
            idle_raises and session_ok,
            {"idle_rejected": idle_raises, "running_accepted": session_ok},
        ),
    ]


def _safety_checks() -> tuple[list[dict], dict]:
    profile = load_profile("veh_sedan")
    map_data = load_map("straight_road")
    monitor = SafetyMonitor(map_data=map_data, profile=profile, scenario={"time_limit": 60.0})
    snapshot = {
        "sim_time": 1.0,
        "ego": {
            "x": 0.0,
            "y": 0.0,
            "heading": 0.0,
            "speed_mps": 2.0,
            "lane_id": "sr_eb",
            "lane_s": 0.0,
        },
        "actors": [],
        "sensor_health": {},
    }
    clean_check = {
        "edge_overshoot_m": 0.0,
        "offset_m": 0.0,
        "inside_bounds": True,
        "lane_id": "sr_eb",
    }
    clean = monitor.evaluate(
        snapshot=snapshot, collisions=[], lane_check=clean_check, telemetry_gap_s=0.1
    )
    collision = monitor.evaluate(
        snapshot={**snapshot, "sim_time": 2.0},
        collisions=[{"actor_id": "actor-1", "kind": "vehicle"}],
        lane_check=clean_check,
        telemetry_gap_s=0.1,
    )
    monitor.reset()
    invalid = monitor.evaluate(
        snapshot={
            **snapshot,
            "sim_time": 3.0,
            "ego": {**snapshot["ego"], "speed_mps": float("nan")},
        },
        collisions=[],
        lane_check=clean_check,
        telemetry_gap_s=0.1,
    )
    controller = VehicleController(profile)
    emergency = controller.compute(
        snapshot["ego"],
        {"target_speed_mps": 8.0, "target_point": [10.0, 0.0], "target_speed_kmh": 28.8},
        0.1,
        emergency=True,
    )
    return [
        check(
            "ai_safety_monitor_clean_tick",
            clean["events"] == [] and clean["emergency_requested"] is False,
            len(clean["events"]),
        ),
        check(
            "ai_safety_monitor_collision",
            collision["emergency_requested"] is True
            and any(event["rule"] == "collision" for event in collision["events"])
            and collision["latched_reason"] == "collision:actor-1",
            collision["latched_reason"],
        ),
        check(
            "ai_safety_monitor_invalid_state",
            invalid["emergency_requested"] is True
            and any(event["rule"] == "invalid_simulation_state" for event in invalid["events"]),
            invalid["latched_reason"],
        ),
        check(
            "ai_emergency_simulation_stop",
            float(emergency["command"].brake) == 1.0
            and float(emergency["command"].throttle) == 0.0
            and emergency["debug"]["mode"] == "emergency_brake",
            emergency["debug"],
        ),
    ], {"controls": {"clean": clean["events"], "collision": collision["events"]}}


def _model_inventory() -> dict:
    weights: list[str] = []
    for root in (REPO_ROOT / "ai", REPO_ROOT / "models", REPO_ROOT / "backend" / "models"):
        if not root.is_dir():
            continue
        for path in root.rglob("*"):
            if path.is_file() and path.suffix.lower() in WEIGHT_SUFFIXES:
                weights.append(str(path.relative_to(REPO_ROOT)))
    registry_path = REPO_ROOT / "ai" / "model_registry" / "registry.json"
    registry_ids = []
    if registry_path.is_file():
        registry = json.loads(registry_path.read_text(encoding="utf-8"))
        registry_ids = [item["id"] for item in registry.get("models", [])]
    return {
        "installed": bool(weights),
        "weights": weights,
        "status": "MODEL_INSTALLED" if weights else "MODEL_NOT_INSTALLED",
        "registry_ids": registry_ids,
        "note": "The baseline stack is rule-based; no external neural weights are shipped.",
    }


def _closed_loop_checks(model: dict) -> list[dict]:
    live_enabled = __import__("os").environ.get("CARLA_LIVE_ENABLED", "").strip().lower() in (
        "1",
        "true",
        "yes",
        "on",
    )
    closed_loop_status = "BLOCKED"
    reason = (
        "No CARLA live scenario orchestration for the project controller was executed; "
        "fixture planner/controller checks cannot be reported as AI_CLOSED_LOOP_PASS."
    )
    if live_enabled:
        reason = (
            "CARLA_LIVE_ENABLED is set, but this fixture script does not drive a live "
            "closed-loop scenario; the GPU live workflow owns that result."
        )
    return [
        check(
            "ai_model_weights",
            True,
            {"status": model["status"], "weights": model["weights"]},
        ),
        check(
            "ai_closed_loop_not_claimed",
            closed_loop_status != "AI_CLOSED_LOOP_PASS",
            {"status": closed_loop_status, "reason": reason},
        ),
    ]


def run() -> dict:
    model = _model_inventory()
    runtime_checks, runtime_details = _runtime_checks()
    safety_checks, safety_details = _safety_checks()
    checks = _schema_checks() + _coordinate_checks() + runtime_checks + _adapter_checks()
    checks += safety_checks + _closed_loop_checks(model)
    return {
        "kind": "ai",
        "label": "FIXTURE_AI_CONTRACT_VALIDATION",
        "data_source": "fixture",
        "status": summarize(checks),
        "generated_at": utc_now(),
        "model_status": model["status"],
        "model": model,
        "controller_status": "PASS"
        if all(c["status"] == "PASS" for c in runtime_checks)
        else "FAIL",
        "ai_closed_loop_status": "BLOCKED",
        "ai_closed_loop_reason": (
            "AI_CLOSED_LOOP_PASS requires the project controller to complete a real CARLA "
            "live scenario; fixture runs are never counted."
        ),
        "checks": checks,
        "details": {**runtime_details, **safety_details},
        "simulation_only": True,
        "real_vehicle_control": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default="reports/overnight/ai-results.json")
    parser.add_argument("--print", action="store_true", dest="echo")
    args = parser.parse_args()
    payload = run()
    write_json(args.out, payload)
    if args.echo:
        print(
            json.dumps(
                {
                    "status": payload["status"],
                    "model_status": payload["model_status"],
                    "ai_closed_loop_status": payload["ai_closed_loop_status"],
                    "failed": [c["name"] for c in payload["checks"] if c["status"] != "PASS"],
                },
                indent=2,
            )
        )
    return 0 if payload["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
