"""Scenario library loader and validation."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from .maps import load_map
from .profiles import list_profiles

SCENARIOS_DIR = Path(__file__).resolve().parents[1] / "scenarios"

REQUIRED_FIELDS = (
    "scenario_id",
    "scenario_name",
    "description",
    "difficulty",
    "environment",
    "map_id",
    "vehicle_profile",
    "traffic_configuration",
    "weather_configuration",
    "initial_conditions",
    "random_seed",
    "time_limit",
    "expected_safety_properties",
    "evaluation_configuration",
)

EVENT_TYPES = ("spawn_pedestrian", "spawn_obstacle", "lead_vehicle_brake", "sensor_failure")
DIFFICULTIES = ("easy", "medium", "hard")


def validate_scenario(raw: dict, profile_ids: set[str] | None = None) -> list[str]:
    errors: list[str] = []
    if not isinstance(raw, dict):
        return ["scenario must be an object"]
    for field in REQUIRED_FIELDS:
        if field not in raw:
            errors.append(f"missing required field '{field}'")
    if errors:
        return errors

    try:
        load_map(raw["map_id"])
    except FileNotFoundError:
        errors.append(f"map '{raw['map_id']}' does not exist")

    profile_ids = profile_ids or {p.id for p in list_profiles()}
    if raw["vehicle_profile"] not in profile_ids:
        errors.append(f"vehicle profile '{raw['vehicle_profile']}' is not registered")

    if raw["difficulty"] not in DIFFICULTIES:
        errors.append(f"difficulty must be one of {DIFFICULTIES}")

    seed = raw["random_seed"]
    if not isinstance(seed, int) or not 0 <= seed <= 2**31 - 1:
        errors.append("random_seed must be a non-negative 32-bit integer")

    limit = raw["time_limit"]
    if not isinstance(limit, (int, float)) or not 5 <= limit <= 600:
        errors.append("time_limit must be between 5 and 600 seconds")

    weather = raw["weather_configuration"]
    if not 0.0 <= float(weather.get("visibility", -1)) <= 1.0:
        errors.append("weather.visibility must be within [0, 1]")
    if not 0.1 <= float(weather.get("friction", -1)) <= 1.0:
        errors.append("weather.friction must be within [0.1, 1]")

    expected = raw["expected_safety_properties"]
    for key in (
        "max_collisions",
        "max_lane_violations",
        "min_route_completion_pct",
        "max_red_light_violations",
        "max_emergency_stops",
    ):
        if key not in expected:
            errors.append(f"expected_safety_properties missing '{key}'")

    for event in raw.get("scripted_events", []):
        if event.get("type") not in EVENT_TYPES:
            errors.append(f"unsupported scripted event type '{event.get('type')}'")
        if not isinstance(event.get("at_sim_time"), (int, float)) or event["at_sim_time"] < 0:
            errors.append("scripted event at_sim_time must be a non-negative number")

    builtin_ids = {p.id for p in list_profiles()}
    for vehicle in raw["traffic_configuration"].get("vehicles", []):
        if vehicle.get("profile", "veh_sedan") not in builtin_ids:
            errors.append(f"traffic vehicle '{vehicle.get('id')}' uses unknown profile")
        if "lane" not in vehicle or "s" not in vehicle:
            errors.append(f"traffic vehicle '{vehicle.get('id')}' needs lane and s")

    mode = raw.get("sensor_configuration", {}).get("perception_mode", "ground_truth")
    if mode not in ("ground_truth", "demo_perception"):
        errors.append(
            "sensor_configuration.perception_mode must be ground_truth or demo_perception"
        )
    return errors


@lru_cache(maxsize=64)
def load_scenario(scenario_id: str) -> dict:
    path = SCENARIOS_DIR / f"{scenario_id}.json"
    if not path.exists():
        raise FileNotFoundError(f"unknown scenario '{scenario_id}'")
    return json.loads(path.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def list_scenarios() -> tuple[dict, ...]:
    items = []
    for path in sorted(SCENARIOS_DIR.glob("*.json")):
        raw = json.loads(path.read_text(encoding="utf-8"))
        items.append(raw)
    return tuple(items)


def scenario_summary(raw: dict) -> dict:
    return {
        "scenario_id": raw["scenario_id"],
        "scenario_name": raw["scenario_name"],
        "description": raw["description"],
        "difficulty": raw["difficulty"],
        "environment": raw["environment"],
        "map_id": raw["map_id"],
        "vehicle_profile": raw["vehicle_profile"],
        "random_seed": raw["random_seed"],
        "time_limit": raw["time_limit"],
        "traffic_density": raw["traffic_configuration"].get("density", "low"),
        "weather": raw["weather_configuration"].get("condition", "clear"),
        "tags": raw.get("tags", []),
    }
