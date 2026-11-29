"""Contract tests for the typed AI pipeline interfaces and model labelling."""

from __future__ import annotations

from backend.app.ai import (
    ControlInterface,
    PerceptionInterface,
    PlanningInterface,
    PredictionInterface,
    SafetyInterface,
)
from backend.app.control.controller import VehicleController
from backend.app.perception.engine import PerceptionEngine
from backend.app.planning.planner import LanePlanner
from backend.app.prediction.engine import TrajectoryPredictor
from backend.app.safety.monitor import SafetyMonitor
from backend.app.simulator.runtime import Overrides, runtime_from_ids
from simulation.local_simulator.maps import load_map
from simulation.local_simulator.profiles import load_profile
from simulation.local_simulator.scenarios import load_scenario


def test_concrete_engines_satisfy_protocols():
    scenario = load_scenario("scn_urban_straight")
    map_data = load_map(scenario["map_id"])
    profile = load_profile(scenario["vehicle_profile"])

    assert isinstance(PerceptionEngine(seed=0), PerceptionInterface)
    assert isinstance(TrajectoryPredictor(), PredictionInterface)
    assert isinstance(LanePlanner(), PlanningInterface)
    assert isinstance(VehicleController(profile), ControlInterface)
    assert isinstance(
        SafetyMonitor(map_data=map_data, profile=profile, scenario=scenario), SafetyInterface
    )


def test_runtime_engines_are_typed_interfaces():
    scenario = load_scenario("scn_urban_straight")
    runtime = runtime_from_ids(
        scenario=scenario,
        profile_id=scenario["vehicle_profile"],
        model_id="model_stack_baseline_v1",
        overrides=Overrides(seed=5),
    )
    assert isinstance(runtime.perception, PerceptionInterface)
    assert isinstance(runtime.predictor, PredictionInterface)
    assert isinstance(runtime.planner, PlanningInterface)
    assert isinstance(runtime.controller, ControlInterface)
    assert isinstance(runtime.safety, SafetyInterface)


def test_model_metadata_separates_demo_and_validated():
    scenario = load_scenario("scn_urban_straight")
    validated = runtime_from_ids(
        scenario=scenario,
        profile_id=scenario["vehicle_profile"],
        model_id="model_stack_baseline_v1",
    )
    validated.set_ids("test_validated", None)
    summary = validated.finalize()
    assert summary["model"]["validated"] is True
    assert summary["model"]["real_world_claims"] == "none"
    assert "simulation" in summary["model"]["validation_scope"].lower()

    demo = runtime_from_ids(
        scenario=scenario,
        profile_id=scenario["vehicle_profile"],
        model_id="model_stack_baseline_v1",
        overrides=Overrides(perception_mode="demo_perception"),
    )
    demo.set_ids("test_demo", None)
    demo_summary = demo.finalize()
    assert demo_summary["model"]["perception_mode"] == "demo_perception"
    assert demo_summary["model"]["validated"] is False
    assert demo_summary["model"]["declared_validated"] is True
