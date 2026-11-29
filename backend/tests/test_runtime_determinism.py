"""Deterministic reproducibility of the full simulation loop."""

from __future__ import annotations

from backend.app.simulator.runtime import Overrides, runtime_from_ids
from simulation.local_simulator.scenarios import load_scenario


def run(scenario_id: str, seed: int) -> dict:
    scenario = load_scenario(scenario_id)
    runtime = runtime_from_ids(
        scenario=scenario,
        profile_id=scenario["vehicle_profile"],
        model_id="model_stack_baseline_v1",
        overrides=Overrides(seed=seed),
    )
    runtime.set_ids(f"test_{scenario_id}_{seed}", None)
    return runtime.run_to_completion()


def test_same_seed_produces_identical_telemetry_hash():
    first = run("scn_urban_straight", 101)
    second = run("scn_urban_straight", 101)
    assert first["reproducibility"]["telemetry_hash"] == second["reproducibility"]["telemetry_hash"]
    assert first["ticks"] == second["ticks"]
    assert first["outcome"] == second["outcome"]
    assert first["metrics"]["collision_count"] == second["metrics"]["collision_count"]
    assert first["telemetry_hash"] == first["reproducibility"]["telemetry_hash"]


def test_runs_have_unique_identity_metadata_and_safety_boundary():
    summary = run("scn_static_obstacle", 7)
    assert summary["scenario"]["scenario_id"] == "scn_static_obstacle"
    assert summary["profile"]["simulated"] is True
    assert "Simulation-only" in summary["safety_boundary"]
    assert summary["metrics"]["route_completion_pct"] >= 0.0
    assert summary["reproducibility"]["seed"] == 7
