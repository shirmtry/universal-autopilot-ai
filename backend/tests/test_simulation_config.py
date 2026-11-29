"""Timestep contract, configurable integration and reset/recovery for the simulator."""

from __future__ import annotations

import math

import pytest

from backend.app.simulator.runtime import Overrides, runtime_from_ids
from simulation.local_simulator.dynamics import (
    ControlCommand,
    VehicleState,
    step_vehicle,
    validate_timestep,
)
from simulation.local_simulator.engine import DEFAULT_DT, LocalSimulator
from simulation.local_simulator.maps import load_map
from simulation.local_simulator.profiles import load_profile
from simulation.local_simulator.scenarios import load_scenario


@pytest.mark.parametrize("bad", [0.0, -0.1, float("nan"), float("inf"), 0.6, 1e-6, "0.1", True])
def test_validate_timestep_rejects_invalid_values(bad):
    with pytest.raises(ValueError):
        validate_timestep(bad)


@pytest.mark.parametrize("good", [0.001, 0.02, 0.05, 0.1, 0.25, 0.5])
def test_validate_timestep_accepts_sane_values(good):
    assert validate_timestep(good) == float(good)


def test_simulator_defaults_and_override_timestep():
    scenario = load_scenario("scn_urban_straight")
    map_data = load_map(scenario["map_id"])
    profile = load_profile(scenario["vehicle_profile"])
    default_sim = LocalSimulator(scenario, map_data, profile)
    assert default_sim.dt == DEFAULT_DT
    custom_sim = LocalSimulator(scenario, map_data, profile, dt=0.05)
    assert custom_sim.dt == 0.05
    with pytest.raises(ValueError):
        LocalSimulator(scenario, map_data, profile, dt=0.0)


def test_step_rejects_bad_timestep_override():
    scenario = load_scenario("scn_urban_straight")
    sim = LocalSimulator(
        scenario, load_map(scenario["map_id"]), load_profile(scenario["vehicle_profile"])
    )
    with pytest.raises(ValueError):
        sim.step(ControlCommand(throttle=0.2), dt=0.0)
    with pytest.raises(ValueError):
        sim.step(ControlCommand(throttle=0.2), dt=float("nan"))


def test_reset_restores_initial_state():
    scenario = load_scenario("scn_urban_straight")
    sim = LocalSimulator(
        scenario, load_map(scenario["map_id"]), load_profile(scenario["vehicle_profile"])
    )
    start = sim.snapshot()
    for _ in range(15):
        sim.step(ControlCommand(throttle=1.0))
    assert sim.tick == 15
    assert sim.distance_m > 0.0
    sim.reset()
    after = sim.snapshot()
    assert sim.tick == 0
    assert sim.distance_m == 0.0
    assert after["ego"]["x"] == pytest.approx(start["ego"]["x"])
    assert after["ego"]["y"] == pytest.approx(start["ego"]["y"])
    assert after["ego"]["speed_mps"] == pytest.approx(start["ego"]["speed_mps"])


def test_coasting_physics_is_stable_across_timesteps():
    profile = load_profile("veh_sedan")
    start = VehicleState(x=0.0, y=0.0, heading=0.0, speed=12.0)
    coarse = start
    for _ in range(10):
        coarse = step_vehicle(coarse, profile, ControlCommand(), dt=0.1)
    fine = start
    for _ in range(20):
        fine = step_vehicle(fine, profile, ControlCommand(), dt=0.05)
    # Explicit Euler may drift slightly, but two sane timesteps must agree closely.
    assert coarse.speed == pytest.approx(fine.speed, abs=0.05)
    assert coarse.x == pytest.approx(fine.x, abs=0.1)


def test_runtime_records_effective_timestep():
    scenario = load_scenario("scn_urban_straight")
    runtime = runtime_from_ids(
        scenario=scenario,
        profile_id=scenario["vehicle_profile"],
        model_id="model_stack_baseline_v1",
        overrides=Overrides(seed=11, dt=0.05, time_limit=6.0),
    )
    runtime.set_ids("test_dt_config", None)
    frame = runtime.tick()
    assert frame["dt_s"] == 0.05
    summary = runtime.finalize()
    assert summary["simulation_config"]["dt_s"] == 0.05
    assert summary["simulation_config"]["tick_hz"] == pytest.approx(20.0)
    assert summary["simulation_config"]["overrides"]["dt"] == 0.05


def test_runtime_rejects_invalid_dt_override():
    scenario = load_scenario("scn_urban_straight")
    with pytest.raises(ValueError):
        runtime_from_ids(
            scenario=scenario,
            profile_id=scenario["vehicle_profile"],
            model_id="model_stack_baseline_v1",
            overrides=Overrides(dt=0.0),
        )


def test_dt_is_finite_and_time_advances_exactly():
    scenario = load_scenario("scn_urban_straight")
    runtime = runtime_from_ids(
        scenario=scenario,
        profile_id=scenario["vehicle_profile"],
        model_id="model_stack_baseline_v1",
        overrides=Overrides(seed=3, dt=0.05),
    )
    runtime.set_ids("test_dt_time", None)
    for _ in range(20):
        runtime.tick()
    assert runtime.sim.sim_time == pytest.approx(1.0, abs=1e-9)
    assert math.isfinite(runtime.sim.sim_time)
