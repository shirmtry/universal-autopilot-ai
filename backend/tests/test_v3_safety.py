"""Tests for the V3 independent safety monitor and trajectory validation."""

from __future__ import annotations

import math

import pytest

from backend.app.v3.planning import ade_fde, prediction_summary, validate_trajectory
from backend.app.v3.safety import EmergencyStopRecorder, SafetyMonitorV3


# --------------------------------------------------------------------- safety
def test_healthy_state_raises_no_events():
    monitor = SafetyMonitorV3()
    result = monitor.evaluate(
        sensor_health={"camera": {"healthy": True}, "lidar": {"healthy": True}},
        sync_state="synced",
        sim_connected=True,
        pre_execution_valid=True,
    )
    assert result["events"] == []
    assert result["emergency_active"] is False


def test_sensor_blackout_latches_emergency():
    monitor = SafetyMonitorV3()
    result = monitor.evaluate(
        sensor_health={"camera": {"healthy": False}, "lidar": {"healthy": False}}
    )
    rules = [event["rule"] for event in result["events"]]
    assert "sensor_blackout" in rules
    assert result["emergency_active"] is True
    assert result["latched_reason"] == "sensor_blackout"


def test_single_sensor_failure_is_warning_only():
    monitor = SafetyMonitorV3()
    result = monitor.evaluate(
        sensor_health={"camera": {"healthy": True}, "lidar": {"healthy": False}}
    )
    assert [event["rule"] for event in result["events"]] == ["sensor_degraded"]
    assert result["emergency_active"] is False


def test_controller_timeout_and_disconnect_are_critical():
    monitor = SafetyMonitorV3(controller_timeout_s=0.5)
    result = monitor.evaluate(controller_last_seen_s=0.9, sim_connected=False)
    rules = {event["rule"] for event in result["events"]}
    assert {"controller_timeout", "simulator_disconnect"} <= rules
    assert result["emergency_active"] is True


def test_invalid_trajectory_and_collision_are_critical():
    monitor = SafetyMonitorV3()
    result = monitor.evaluate(collisions=1, pre_execution_valid=False)
    rules = {event["rule"] for event in result["events"]}
    assert {"collision", "invalid_trajectory"} <= rules


def test_warning_does_not_latch_and_latch_persists():
    monitor = SafetyMonitorV3(prediction_uncertainty_limit_m=1.0)
    warning = monitor.evaluate(prediction_uncertainty_m=2.0, lane_violation=True)
    assert warning["emergency_active"] is False
    monitor.evaluate(pre_execution_valid=False)
    assert monitor.emergency_active is True
    later = monitor.evaluate()  # healthy again
    assert later["emergency_active"] is True  # latched until reset
    monitor.reset()
    assert monitor.evaluate()["emergency_active"] is False


def test_sync_issue_is_reported():
    monitor = SafetyMonitorV3()
    result = monitor.evaluate(sync_state="timestamp_mismatch")
    assert result["events"][0]["rule"] == "sensor_synchronization"


# ------------------------------------------------------------- emergency stop
def test_emergency_stop_latency_pass_and_fail():
    recorder = EmergencyStopRecorder(max_latency_s=0.2)
    recorder.trigger("sensor_blackout", 1.0, "safety_monitor")
    record = recorder.stop_applied(1.05)
    assert record["latency_s"] == pytest.approx(0.05)
    assert record["verification_outcome"] == "pass"

    recorder.trigger("collision", 2.0, "safety_monitor")
    slow = recorder.stop_applied(2.5)
    assert slow["verification_outcome"] == "fail"
    assert len(recorder.records()) == 2


def test_emergency_stop_requires_trigger():
    with pytest.raises(RuntimeError):
        EmergencyStopRecorder().stop_applied(1.0)


# ------------------------------------------------------------------ validation
def test_valid_straight_trajectory():
    trajectory = [(float(i), 0.0) for i in range(6)]
    result = validate_trajectory(trajectory, dt=0.1, max_speed_mps=20.0)
    assert result["valid"] is True
    assert result["point_count"] == 6


def test_empty_and_malformed_trajectories():
    assert validate_trajectory([], dt=0.1, max_speed_mps=10.0)["valid"] is False
    assert validate_trajectory([{"y": 1.0}], dt=0.1, max_speed_mps=10.0)["valid"] is False


def test_overspeed_and_discontinuity_detected():
    over = validate_trajectory([(0.0, 0.0), (1.0, 0.0)], dt=0.1, max_speed_mps=5.0, max_step_m=5.0)
    assert any(issue["rule"] == "overspeed" for issue in over["issues"])
    jump = validate_trajectory([(0.0, 0.0), (5.0, 0.0)], dt=0.1, max_speed_mps=20.0, max_step_m=1.0)
    assert any(issue["rule"] == "discontinuity" for issue in jump["issues"])


def test_heading_jump_and_non_finite_detected():
    turn = [(0.0, 0.0), (1.0, 0.0), (2.0, 0.0), (2.0, 1.0)]
    result = validate_trajectory(turn, dt=0.1, max_speed_mps=20.0)
    assert any(issue["rule"] == "heading_jump" for issue in result["issues"])
    nan = [(0.0, 0.0), (math.nan, 0.0)]
    assert any(
        issue["rule"] == "non_finite"
        for issue in validate_trajectory(nan, dt=0.1, max_speed_mps=20.0)["issues"]
    )


# ------------------------------------------------------------------ prediction
def test_ade_fde():
    truth = [(0.0, 0.0), (1.0, 0.0), (2.0, 0.0)]
    assert ade_fde(truth, truth) == {"ade": 0.0, "fde": 0.0, "horizon": 3}
    predicted = [(0.0, 0.0), (1.0, 1.0), (2.0, 2.0)]
    metrics = ade_fde(predicted, truth)
    assert metrics["ade"] == pytest.approx((0 + 1 + 2) / 3, abs=1e-3)
    assert metrics["fde"] == pytest.approx(2.0)


def test_prediction_summary_marks_ground_truth_comparison():
    summary = prediction_summary([(0.0, 0.0)], None, confidence=0.7, uncertainty_m=0.4)
    assert summary["ground_truth_compared"] is False
    assert "ade" not in summary
    with_truth = prediction_summary([(0.0, 0.0)], [(0.0, 0.0)])
    assert with_truth["ground_truth_compared"] is True
    assert with_truth["ade"] == 0.0
