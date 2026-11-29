"""Independent safety monitor rule coverage using fabricated raw snapshots."""

from __future__ import annotations

import math

from backend.app.safety.monitor import SafetyMonitor
from simulation.local_simulator.maps import load_map
from simulation.local_simulator.profiles import load_profile

PROFILE = load_profile("veh_sedan")
MAP = load_map("straight_road")


def make_monitor(map_data=MAP, time_limit: float = 60.0) -> SafetyMonitor:
    return SafetyMonitor(map_data=map_data, profile=PROFILE, scenario={"time_limit": time_limit})


def snapshot(
    *,
    t: float = 1.0,
    speed: float = 0.0,
    lane_id: str = "sr_eb",
    lane_s: float = 0.0,
    x: float = 0.0,
    y: float = 0.0,
    heading: float = 0.0,
    actors: list | None = None,
    sensor_health: dict | None = None,
) -> dict:
    return {
        "sim_time": t,
        "ego": {
            "x": x,
            "y": y,
            "heading": heading,
            "speed_mps": speed,
            "lane_id": lane_id,
            "lane_s": lane_s,
        },
        "actors": actors or [],
        "sensor_health": sensor_health or {},
    }


def clean_lane_check(**overrides) -> dict:
    base = {"edge_overshoot_m": 0.0, "offset_m": 0.0, "inside_bounds": True, "lane_id": "sr_eb"}
    base.update(overrides)
    return base


def test_clean_tick_has_no_events():
    monitor = make_monitor()
    result = monitor.evaluate(
        snapshot=snapshot(), collisions=[], lane_check=clean_lane_check(), telemetry_gap_s=0.1
    )
    assert result["events"] == []
    assert result["emergency_requested"] is False
    assert result["counts"]["collisions"] == 0


def test_collision_latches_emergency_stop():
    monitor = make_monitor()
    result = monitor.evaluate(
        snapshot=snapshot(speed=5.0),
        collisions=[{"actor_id": "veh_1", "kind": "vehicle"}],
        lane_check=clean_lane_check(),
        telemetry_gap_s=0.1,
    )
    rules = [event["rule"] for event in result["events"]]
    assert "collision" in rules
    assert "emergency_stop" in rules
    assert result["latched_reason"] == "collision:veh_1"
    assert result["emergency_requested"] is True
    assert result["new_emergency"] is True


def test_imminent_collision_uses_raw_pose_gap():
    monitor = make_monitor()
    actor = {
        "id": "veh_lead",
        "kind": "vehicle",
        "x": 8.0,
        "y": 0.0,
        "heading": 0.0,
        "speed_mps": 0.0,
        "length": 4.5,
        "width": 1.8,
        "lane_id": "sr_eb",
        "lane_s": 20.0,
    }
    result = monitor.evaluate(
        snapshot=snapshot(speed=10.0, heading=0.0, actors=[actor]),
        collisions=[],
        lane_check=clean_lane_check(),
        telemetry_gap_s=0.1,
    )
    rules = [event["rule"] for event in result["events"]]
    assert "imminent_collision" in rules
    assert result["emergency_requested"] is True


def test_lane_boundary_and_road_departure_events():
    monitor = make_monitor()
    lane = monitor.evaluate(
        snapshot=snapshot(speed=8.0),
        collisions=[],
        lane_check=clean_lane_check(edge_overshoot_m=0.9),
        telemetry_gap_s=0.1,
    )
    assert any(event["rule"] == "lane_boundary_violation" for event in lane["events"])

    monitor = make_monitor()
    departure = monitor.evaluate(
        snapshot=snapshot(speed=8.0),
        collisions=[],
        lane_check=clean_lane_check(inside_bounds=False),
        telemetry_gap_s=0.1,
    )
    assert any(event["rule"] == "road_departure" for event in departure["events"])
    assert departure["emergency_requested"] is True


def test_invalid_state_detects_negative_and_non_finite_speed():
    monitor = make_monitor()
    negative = monitor.evaluate(
        snapshot=snapshot(speed=-2.0),
        collisions=[],
        lane_check=clean_lane_check(),
        telemetry_gap_s=0.1,
    )
    assert any(event["rule"] == "invalid_simulation_state" for event in negative["events"])

    monitor = make_monitor()
    nan = monitor.evaluate(
        snapshot=snapshot(speed=math.nan),
        collisions=[],
        lane_check=clean_lane_check(),
        telemetry_gap_s=0.1,
    )
    assert any(event["rule"] == "invalid_simulation_state" for event in nan["events"])


def test_sensor_failure_and_missing_telemetry_request_emergency():
    monitor = make_monitor()
    sensor = monitor.evaluate(
        snapshot=snapshot(
            speed=5.0,
            sensor_health={"camera": {"enabled": True, "healthy": False, "failure": "blackout"}},
        ),
        collisions=[],
        lane_check=clean_lane_check(),
        telemetry_gap_s=0.1,
    )
    assert any(event["rule"] == "sensor_failure" for event in sensor["events"])
    assert sensor["sensor_emergency"] is True
    assert sensor["emergency_requested"] is True

    monitor = make_monitor()
    gap = monitor.evaluate(
        snapshot=snapshot(speed=5.0),
        collisions=[],
        lane_check=clean_lane_check(),
        telemetry_gap_s=2.5,
    )
    assert any(event["rule"] == "missing_telemetry" for event in gap["events"])
    assert gap["emergency_requested"] is True


def test_unsafe_spacing_warns_without_emergency():
    monitor = make_monitor()
    actor = {
        "id": "veh_ahead",
        "kind": "vehicle",
        "x": 3.0,
        "y": 0.0,
        "heading": 0.0,
        "speed_mps": 2.0,
        "length": 4.5,
        "width": 1.8,
        "lane_id": "sr_eb",
        "lane_s": 7.0,
    }
    result = monitor.evaluate(
        snapshot=snapshot(speed=6.0, lane_s=0.0, actors=[actor]),
        collisions=[],
        lane_check=clean_lane_check(),
        telemetry_gap_s=0.1,
    )
    assert any(event["rule"] == "unsafe_spacing" for event in result["events"])
    assert result["emergency_requested"] is False


def test_timeout_is_reported_once():
    monitor = make_monitor(time_limit=10.0)
    first = monitor.evaluate(
        snapshot=snapshot(t=10.0), collisions=[], lane_check=clean_lane_check(), telemetry_gap_s=0.1
    )
    assert first["timeout"] is True
    assert any(event["rule"] == "simulation_timeout" for event in first["events"])
    second = monitor.evaluate(
        snapshot=snapshot(t=10.1), collisions=[], lane_check=clean_lane_check(), telemetry_gap_s=0.1
    )
    assert not any(event["rule"] == "simulation_timeout" for event in second["events"])


def test_red_light_crossing_is_a_latched_violation():
    lights_map = load_map("four_way_lights")
    monitor = make_monitor(map_data=lights_map)
    monitor.prev_lane_id = "ew_eb_w"
    # tl_ew is red from t=16s to t=30s (green 13 s, yellow 3 s, red 14 s).
    result = monitor.evaluate(
        snapshot=snapshot(t=20.0, speed=8.0, lane_id="ew_eb_e"),
        collisions=[],
        lane_check=clean_lane_check(lane_id="ew_eb_e"),
        telemetry_gap_s=0.1,
    )
    rules = [event["rule"] for event in result["events"]]
    assert "signal_crossed" in rules
    assert "red_light_violation" in rules
    assert result["latched_reason"] == "red_light:tl_ew"
    assert result["emergency_requested"] is True
