"""Virtual vehicle profile registry and validation (simulation-only vehicles)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

PROFILES_DIR = Path(__file__).resolve().parents[1] / "vehicle_profiles"

CATEGORIES = (
    "compact_car",
    "sedan",
    "suv",
    "pickup_truck",
    "sports_car",
    "electric_car",
    "bus",
    "truck",
    "delivery_vehicle",
    "autonomous_research_vehicle",
)

REQUIRED_FIELDS = (
    "id",
    "name",
    "category",
    "dimensions",
    "mass_kg",
    "wheelbase_m",
    "max_speed_kmh",
    "steering",
    "braking",
    "acceleration",
    "dynamics",
    "sensors",
)


@dataclass(frozen=True)
class VehicleProfile:
    id: str
    name: str
    category: str
    description: str
    length: float
    width: float
    height: float
    mass_kg: float
    wheelbase_m: float
    max_speed_kmh: float
    max_speed_mps: float
    max_steer_deg: float
    max_steer_rate_deg_s: float
    max_decel_mps2: float
    emergency_decel_mps2: float
    max_accel_mps2: float
    max_lateral_accel_mps2: float
    drag_coefficient: float
    rolling_resistance: float
    steer_gain: float
    sensors: dict
    raw: dict

    def to_dict(self) -> dict:
        out = dict(self.raw)
        out["max_speed_mps"] = round(self.max_speed_mps, 3)
        out["simulated"] = True
        return out


def _num(value, label: str, errors: list[str]) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        errors.append(f"{label} must be numeric")
        return 0.0


def validate_profile(raw: dict) -> list[str]:
    errors: list[str] = []
    if not isinstance(raw, dict):
        return ["profile must be an object"]
    for field in REQUIRED_FIELDS:
        if field not in raw:
            errors.append(f"missing required field '{field}'")
    if errors:
        return errors

    pid = str(raw.get("id", ""))
    if not pid or not all(c.isalnum() or c in "_-" for c in pid):
        errors.append("id must contain only letters, digits, '-' or '_'")
    if raw.get("category") not in CATEGORIES:
        errors.append(f"category must be one of {CATEGORIES}")

    dims = raw.get("dimensions", {})
    length = _num(dims.get("length"), "dimensions.length", errors)
    width = _num(dims.get("width"), "dimensions.width", errors)
    if not 2.0 <= length <= 20.0:
        errors.append("dimensions.length must be between 2.0 and 20.0 m")
    if not 1.2 <= width <= 3.0:
        errors.append("dimensions.width must be between 1.2 and 3.0 m")
    if length and width and width >= length:
        errors.append("vehicle width must be smaller than its length")

    mass = _num(raw.get("mass_kg"), "mass_kg", errors)
    if not 300 <= mass <= 45000:
        errors.append("mass_kg must be between 300 and 45000 kg")

    wheelbase = _num(raw.get("wheelbase_m"), "wheelbase_m", errors)
    if length and not 1.5 <= wheelbase <= length:
        errors.append("wheelbase_m must be between 1.5 m and the vehicle length")

    max_speed = _num(raw.get("max_speed_kmh"), "max_speed_kmh", errors)
    if not 20 <= max_speed <= 400:
        errors.append("max_speed_kmh must be between 20 and 400 km/h")

    steering = raw.get("steering", {})
    max_angle = _num(steering.get("max_angle_deg"), "steering.max_angle_deg", errors)
    max_rate = _num(steering.get("max_rate_deg_s"), "steering.max_rate_deg_s", errors)
    if not 5 <= max_angle <= 45:
        errors.append("steering.max_angle_deg must be between 5 and 45 degrees")
    if not 5 <= max_rate <= 200:
        errors.append("steering.max_rate_deg_s must be between 5 and 200 deg/s")

    braking = raw.get("braking", {})
    max_decel = _num(braking.get("max_decel_mps2"), "braking.max_decel_mps2", errors)
    emergency = _num(braking.get("emergency_decel_mps2"), "braking.emergency_decel_mps2", errors)
    if not 1.0 <= max_decel <= 15.0:
        errors.append("braking.max_decel_mps2 must be between 1.0 and 15.0 m/s^2")
    if emergency < max_decel:
        errors.append("emergency deceleration must be at least the service deceleration")

    accel = _num(
        raw.get("acceleration", {}).get("max_accel_mps2"), "acceleration.max_accel_mps2", errors
    )
    if not 0.3 <= accel <= 10.0:
        errors.append("acceleration.max_accel_mps2 must be between 0.3 and 10.0 m/s^2")

    dynamics = raw.get("dynamics", {})
    lat = _num(dynamics.get("max_lateral_accel_mps2"), "dynamics.max_lateral_accel_mps2", errors)
    if not 1.0 <= lat <= 15.0:
        errors.append("dynamics.max_lateral_accel_mps2 must be between 1.0 and 15.0 m/s^2")
    if _num(dynamics.get("drag_coefficient"), "dynamics.drag_coefficient", errors) < 0:
        errors.append("drag_coefficient cannot be negative")

    sensors = raw.get("sensors", {})
    for name in ("camera", "lidar", "radar"):
        cfg = sensors.get(name, {})
        if cfg.get("enabled"):
            rng = _num(cfg.get("range_m"), f"sensors.{name}.range_m", errors)
            if not 1 <= rng <= 500:
                errors.append(f"sensors.{name}.range_m must be between 1 and 500 m")
    return errors


def profile_from_dict(raw: dict) -> VehicleProfile:
    errors = validate_profile(raw)
    if errors:
        raise ValueError("; ".join(errors))
    dims = raw["dimensions"]
    return VehicleProfile(
        id=raw["id"],
        name=raw["name"],
        category=raw["category"],
        description=raw.get("description", ""),
        length=float(dims["length"]),
        width=float(dims["width"]),
        height=float(dims["height"]),
        mass_kg=float(raw["mass_kg"]),
        wheelbase_m=float(raw["wheelbase_m"]),
        max_speed_kmh=float(raw["max_speed_kmh"]),
        max_speed_mps=float(raw["max_speed_kmh"]) / 3.6,
        max_steer_deg=float(raw["steering"]["max_angle_deg"]),
        max_steer_rate_deg_s=float(raw["steering"]["max_rate_deg_s"]),
        max_decel_mps2=float(raw["braking"]["max_decel_mps2"]),
        emergency_decel_mps2=float(raw["braking"]["emergency_decel_mps2"]),
        max_accel_mps2=float(raw["acceleration"]["max_accel_mps2"]),
        max_lateral_accel_mps2=float(raw["dynamics"]["max_lateral_accel_mps2"]),
        drag_coefficient=float(raw["dynamics"].get("drag_coefficient", 0.3)),
        rolling_resistance=float(raw["dynamics"].get("rolling_resistance", 0.012)),
        steer_gain=float(raw["dynamics"].get("steer_gain", 1.0)),
        sensors=raw["sensors"],
        raw=raw,
    )


@lru_cache(maxsize=64)
def load_profile(profile_id: str) -> VehicleProfile:
    path = PROFILES_DIR / f"{profile_id}.json"
    if not path.exists():
        raise FileNotFoundError(f"unknown vehicle profile '{profile_id}'")
    return profile_from_dict(json.loads(path.read_text(encoding="utf-8")))


@lru_cache(maxsize=1)
def list_profiles() -> tuple[VehicleProfile, ...]:
    profiles = []
    for path in sorted(PROFILES_DIR.glob("*.json")):
        profiles.append(profile_from_dict(json.loads(path.read_text(encoding="utf-8"))))
    return tuple(profiles)
