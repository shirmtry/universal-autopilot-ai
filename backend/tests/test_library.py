"""Built-in simulation library integrity: maps, profiles and scenarios."""

from __future__ import annotations

import copy

from simulation.local_simulator.maps import (
    build_route,
    list_maps,
    load_map,
    validate_lane_graph,
)
from simulation.local_simulator.profiles import (
    CATEGORIES,
    list_profiles,
    load_profile,
    validate_profile,
)
from simulation.local_simulator.scenarios import (
    list_scenarios,
    load_scenario,
    scenario_summary,
    validate_scenario,
)


def test_ten_virtual_vehicle_profiles_cover_required_categories():
    profiles = list_profiles()
    assert len(profiles) == 10
    assert {profile.category for profile in profiles} == set(CATEGORIES)
    for profile in profiles:
        assert profile.to_dict()["simulated"] is True
        assert profile.max_speed_mps > 0
        assert profile.max_decel_mps2 > 0


def test_profile_validation_rejects_bad_specs():
    valid = load_profile("veh_sedan").to_dict()
    assert validate_profile(valid) == []

    broken = copy.deepcopy(valid)
    broken["mass_kg"] = -1
    broken["braking"]["emergency_decel_mps2"] = 0.1
    broken["category"] = "spaceship"
    errors = validate_profile(broken)
    assert any("mass_kg" in error for error in errors)
    assert any("emergency deceleration" in error for error in errors)
    assert any("category" in error for error in errors)

    assert validate_profile({"id": "x"})[0].startswith("missing required field")


def test_all_maps_have_connected_lane_graphs():
    maps = list_maps()
    assert len(maps) >= 6
    for map_id in maps:
        map_data = load_map(map_id)
        assert map_data.lanes
        assert validate_lane_graph(map_data) == []
        route = build_route(map_data, [next(iter(map_data.lanes))])
        assert route.length > 0
        point, _ = route.point_at(route.length / 2)
        assert isinstance(point, tuple)


def test_scenario_library_is_valid_and_unique():
    scenarios = list_scenarios()
    assert len(scenarios) >= 20
    ids = [scenario["scenario_id"] for scenario in scenarios]
    assert len(ids) == len(set(ids))
    assert {"scn_emergency_stop", "scn_dense_traffic", "scn_four_way"} <= set(ids)
    profile_ids = {profile.id for profile in list_profiles()}
    for scenario in scenarios:
        assert validate_scenario(scenario, profile_ids) == []
        summary = scenario_summary(scenario)
        assert summary["difficulty"] in ("easy", "medium", "hard")
        assert summary["time_limit"] >= 5.0


def test_scenario_validation_detects_invalid_references():
    scenario = copy.deepcopy(load_scenario("scn_urban_straight"))
    scenario["map_id"] = "missing_map"
    scenario["vehicle_profile"] = "missing_profile"
    scenario["time_limit"] = 1
    errors = validate_scenario(scenario)
    assert any("map" in error for error in errors)
    assert any("vehicle profile" in error for error in errors)
    assert any("time_limit" in error for error in errors)
