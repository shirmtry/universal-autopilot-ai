"""Validate the built-in map, profile and scenario library (CI helper)."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from simulation.local_simulator.maps import list_maps, load_map, validate_lane_graph
from simulation.local_simulator.profiles import list_profiles, validate_profile
from simulation.local_simulator.scenarios import list_scenarios, validate_scenario


def main() -> int:
    failures: list[str] = []

    profiles = list_profiles()
    for profile in profiles:
        for error in validate_profile(profile.raw):
            failures.append(f"profile {profile.id}: {error}")
    print(f"profiles: {len(profiles)} checked")

    maps = list_maps()
    for map_id in maps:
        map_data = load_map(map_id)
        for error in validate_lane_graph(map_data):
            failures.append(f"map {map_id}: {error}")
    print(f"maps: {len(maps)} checked")

    scenarios = list_scenarios()
    profile_ids = {profile.id for profile in profiles}
    seen: set[str] = set()
    for scenario in scenarios:
        scenario_id = scenario.get("scenario_id", "<unknown>")
        if scenario_id in seen:
            failures.append(f"scenario {scenario_id}: duplicate id")
        seen.add(scenario_id)
        for error in validate_scenario(scenario, profile_ids):
            failures.append(f"scenario {scenario_id}: {error}")
    print(f"scenarios: {len(scenarios)} checked")

    if len(profiles) != 10:
        failures.append(f"expected 10 vehicle profiles, found {len(profiles)}")
    if len(scenarios) < 20:
        failures.append(f"expected at least 20 scenarios, found {len(scenarios)}")

    if failures:
        print("\nvalidation failures:")
        for failure in failures:
            print(f"  - {failure}")
        return 1
    print("\nlibrary validation passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
