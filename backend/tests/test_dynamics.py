"""Single-track dynamics: acceleration, braking, steering rate limits."""

from __future__ import annotations

import math

import pytest

from simulation.local_simulator.dynamics import (
    ControlCommand,
    VehicleState,
    braking_distance,
    step_vehicle,
)
from simulation.local_simulator.profiles import VehicleProfile, load_profile


@pytest.fixture(scope="module")
def profile() -> VehicleProfile:
    return load_profile("veh_sedan")


def test_braking_distance_formula():
    assert braking_distance(10.0, 5.0) == pytest.approx(10.0)
    assert braking_distance(0.0, 5.0) == 0.0
    assert braking_distance(10.0, 0.0) == math.inf


def test_throttle_accelerates_but_never_exceeds_profile_limit(profile):
    state = VehicleState(x=0.0, y=0.0, heading=0.0, speed=0.0)
    for _ in range(400):
        state = step_vehicle(state, profile, ControlCommand(throttle=1.0), dt=0.1)
    assert state.speed > 1.0
    assert state.speed <= profile.max_speed_mps + 1e-9
    assert state.x > 0.0


def test_emergency_brake_stops_vehicle(profile):
    state = VehicleState(x=0.0, y=0.0, heading=0.0, speed=20.0)
    for _ in range(120):
        state = step_vehicle(state, profile, ControlCommand(brake=1.0, emergency=True), dt=0.1)
    assert state.speed == 0.0


def test_steering_is_rate_limited(profile):
    state = VehicleState(x=0.0, y=0.0, heading=0.0, speed=8.0)
    after = step_vehicle(state, profile, ControlCommand(steer=math.pi), dt=0.1)
    max_delta = math.radians(profile.max_steer_rate_deg_s) * 0.1
    assert abs(after.steer) <= max_delta + 1e-9
    assert abs(after.steer) <= math.radians(profile.max_steer_deg) + 1e-9


def test_friction_reduces_braking_effectiveness(profile):
    dry = VehicleState(x=0.0, y=0.0, heading=0.0, speed=15.0)
    wet = VehicleState(x=0.0, y=0.0, heading=0.0, speed=15.0)
    for _ in range(10):
        dry = step_vehicle(dry, profile, ControlCommand(brake=1.0), dt=0.1, friction=1.0)
        wet = step_vehicle(wet, profile, ControlCommand(brake=1.0), dt=0.1, friction=0.4)
    assert wet.speed > dry.speed


def test_zero_speed_has_no_residual_acceleration(profile):
    state = VehicleState(x=0.0, y=0.0, heading=0.0, speed=0.0)
    after = step_vehicle(state, profile, ControlCommand(), dt=0.1)
    assert after.speed == 0.0
    assert after.accel == 0.0
