"""Generate the virtual vehicle profile library (all vehicles are simulated only)."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "simulation" / "vehicle_profiles"

PROFILES = [
    {
        "id": "veh_compact",
        "name": "Compact City Car",
        "category": "compact_car",
        "description": "Light, narrow city car with a short wheelbase and limited top speed.",
        "dimensions": {"length": 3.7, "width": 1.68, "height": 1.5},
        "mass_kg": 1050,
        "wheelbase_m": 2.45,
        "max_speed_kmh": 160,
        "steering": {"max_angle_deg": 38, "max_rate_deg_s": 110},
        "braking": {"max_decel_mps2": 8.0, "emergency_decel_mps2": 9.0},
        "acceleration": {"max_accel_mps2": 2.6},
        "dynamics": {
            "max_lateral_accel_mps2": 7.0,
            "drag_coefficient": 0.33,
            "rolling_resistance": 0.013,
            "steer_gain": 1.0,
        },
        "sensors": {
            "camera": {"enabled": True, "range_m": 80, "fov_deg": 90},
            "lidar": {"enabled": True, "range_m": 50},
            "radar": {"enabled": False, "range_m": 0},
        },
    },
    {
        "id": "veh_sedan",
        "name": "Mid-size Sedan",
        "category": "sedan",
        "description": "Balanced reference vehicle used as the default research platform.",
        "dimensions": {"length": 4.7, "width": 1.82, "height": 1.45},
        "mass_kg": 1500,
        "wheelbase_m": 2.75,
        "max_speed_kmh": 210,
        "steering": {"max_angle_deg": 35, "max_rate_deg_s": 90},
        "braking": {"max_decel_mps2": 8.5, "emergency_decel_mps2": 9.5},
        "acceleration": {"max_accel_mps2": 3.2},
        "dynamics": {
            "max_lateral_accel_mps2": 7.8,
            "drag_coefficient": 0.29,
            "rolling_resistance": 0.012,
            "steer_gain": 1.0,
        },
        "sensors": {
            "camera": {"enabled": True, "range_m": 90, "fov_deg": 100},
            "lidar": {"enabled": True, "range_m": 60},
            "radar": {"enabled": True, "range_m": 120},
        },
    },
    {
        "id": "veh_suv",
        "name": "Family SUV",
        "category": "suv",
        "description": "Heavier, taller vehicle with a longer stopping distance.",
        "dimensions": {"length": 4.85, "width": 1.95, "height": 1.78},
        "mass_kg": 1950,
        "wheelbase_m": 2.85,
        "max_speed_kmh": 190,
        "steering": {"max_angle_deg": 32, "max_rate_deg_s": 80},
        "braking": {"max_decel_mps2": 7.6, "emergency_decel_mps2": 8.4},
        "acceleration": {"max_accel_mps2": 2.8},
        "dynamics": {
            "max_lateral_accel_mps2": 6.6,
            "drag_coefficient": 0.35,
            "rolling_resistance": 0.014,
            "steer_gain": 0.95,
        },
        "sensors": {
            "camera": {"enabled": True, "range_m": 95, "fov_deg": 100},
            "lidar": {"enabled": True, "range_m": 60},
            "radar": {"enabled": True, "range_m": 130},
        },
    },
    {
        "id": "veh_pickup",
        "name": "Pickup Truck",
        "category": "pickup_truck",
        "description": "Long wheelbase pickup with modest grip when unladen.",
        "dimensions": {"length": 5.4, "width": 2.0, "height": 1.85},
        "mass_kg": 2200,
        "wheelbase_m": 3.3,
        "max_speed_kmh": 175,
        "steering": {"max_angle_deg": 30, "max_rate_deg_s": 70},
        "braking": {"max_decel_mps2": 7.2, "emergency_decel_mps2": 8.0},
        "acceleration": {"max_accel_mps2": 2.5},
        "dynamics": {
            "max_lateral_accel_mps2": 5.9,
            "drag_coefficient": 0.42,
            "rolling_resistance": 0.016,
            "steer_gain": 0.9,
        },
        "sensors": {
            "camera": {"enabled": True, "range_m": 80, "fov_deg": 95},
            "lidar": {"enabled": False, "range_m": 0},
            "radar": {"enabled": True, "range_m": 120},
        },
    },
    {
        "id": "veh_sports",
        "name": "Sports Coupe",
        "category": "sports_car",
        "description": "High-grip, high-acceleration platform with a very low roofline.",
        "dimensions": {"length": 4.5, "width": 1.9, "height": 1.25},
        "mass_kg": 1380,
        "wheelbase_m": 2.6,
        "max_speed_kmh": 290,
        "steering": {"max_angle_deg": 32, "max_rate_deg_s": 120},
        "braking": {"max_decel_mps2": 10.5, "emergency_decel_mps2": 11.5},
        "acceleration": {"max_accel_mps2": 5.2},
        "dynamics": {
            "max_lateral_accel_mps2": 10.5,
            "drag_coefficient": 0.30,
            "rolling_resistance": 0.010,
            "steer_gain": 1.12,
        },
        "sensors": {
            "camera": {"enabled": True, "range_m": 100, "fov_deg": 95},
            "lidar": {"enabled": True, "range_m": 70},
            "radar": {"enabled": True, "range_m": 140},
        },
    },
    {
        "id": "veh_ev",
        "name": "Electric Sedan",
        "category": "electric_car",
        "description": "Battery-electric sedan with instant torque and regenerative deceleration.",
        "dimensions": {"length": 4.8, "width": 1.88, "height": 1.46},
        "mass_kg": 1850,
        "wheelbase_m": 2.9,
        "max_speed_kmh": 225,
        "steering": {"max_angle_deg": 34, "max_rate_deg_s": 95},
        "braking": {"max_decel_mps2": 9.0, "emergency_decel_mps2": 10.0},
        "acceleration": {"max_accel_mps2": 4.4},
        "dynamics": {
            "max_lateral_accel_mps2": 8.4,
            "drag_coefficient": 0.23,
            "rolling_resistance": 0.011,
            "steer_gain": 1.02,
        },
        "sensors": {
            "camera": {"enabled": True, "range_m": 110, "fov_deg": 110},
            "lidar": {"enabled": True, "range_m": 80},
            "radar": {"enabled": True, "range_m": 160},
        },
    },
    {
        "id": "veh_bus",
        "name": "City Bus",
        "category": "bus",
        "description": "Long, heavy transit bus with a wide swept path through corners.",
        "dimensions": {"length": 12.0, "width": 2.55, "height": 3.2},
        "mass_kg": 13000,
        "wheelbase_m": 5.9,
        "max_speed_kmh": 100,
        "steering": {"max_angle_deg": 26, "max_rate_deg_s": 45},
        "braking": {"max_decel_mps2": 5.2, "emergency_decel_mps2": 6.0},
        "acceleration": {"max_accel_mps2": 1.4},
        "dynamics": {
            "max_lateral_accel_mps2": 3.8,
            "drag_coefficient": 0.6,
            "rolling_resistance": 0.020,
            "steer_gain": 0.75,
        },
        "sensors": {
            "camera": {"enabled": True, "range_m": 85, "fov_deg": 120},
            "lidar": {"enabled": True, "range_m": 50},
            "radar": {"enabled": True, "range_m": 100},
        },
    },
    {
        "id": "veh_truck",
        "name": "Heavy Truck",
        "category": "truck",
        "description": "Articulated-style heavy truck model with very long braking distances.",
        "dimensions": {"length": 14.5, "width": 2.5, "height": 3.6},
        "mass_kg": 22000,
        "wheelbase_m": 6.4,
        "max_speed_kmh": 90,
        "steering": {"max_angle_deg": 24, "max_rate_deg_s": 40},
        "braking": {"max_decel_mps2": 4.6, "emergency_decel_mps2": 5.4},
        "acceleration": {"max_accel_mps2": 1.1},
        "dynamics": {
            "max_lateral_accel_mps2": 3.2,
            "drag_coefficient": 0.72,
            "rolling_resistance": 0.022,
            "steer_gain": 0.7,
        },
        "sensors": {
            "camera": {"enabled": True, "range_m": 80, "fov_deg": 110},
            "lidar": {"enabled": True, "range_m": 55},
            "radar": {"enabled": True, "range_m": 120},
        },
    },
    {
        "id": "veh_delivery",
        "name": "Delivery Van",
        "category": "delivery_vehicle",
        "description": "Short-hop delivery van with frequent stop-start dynamics.",
        "dimensions": {"length": 5.4, "width": 1.95, "height": 2.3},
        "mass_kg": 2500,
        "wheelbase_m": 3.1,
        "max_speed_kmh": 130,
        "steering": {"max_angle_deg": 33, "max_rate_deg_s": 85},
        "braking": {"max_decel_mps2": 7.4, "emergency_decel_mps2": 8.2},
        "acceleration": {"max_accel_mps2": 2.2},
        "dynamics": {
            "max_lateral_accel_mps2": 5.8,
            "drag_coefficient": 0.40,
            "rolling_resistance": 0.016,
            "steer_gain": 0.92,
        },
        "sensors": {
            "camera": {"enabled": True, "range_m": 85, "fov_deg": 100},
            "lidar": {"enabled": True, "range_m": 50},
            "radar": {"enabled": True, "range_m": 110},
        },
    },
    {
        "id": "veh_research",
        "name": "Autonomous Research Vehicle",
        "category": "autonomous_research_vehicle",
        "description": "Instrumented simulation-only research platform with a full sensor suite.",
        "dimensions": {"length": 4.9, "width": 1.95, "height": 1.62},
        "mass_kg": 1750,
        "wheelbase_m": 2.95,
        "max_speed_kmh": 200,
        "steering": {"max_angle_deg": 36, "max_rate_deg_s": 100},
        "braking": {"max_decel_mps2": 9.2, "emergency_decel_mps2": 10.2},
        "acceleration": {"max_accel_mps2": 3.6},
        "dynamics": {
            "max_lateral_accel_mps2": 8.2,
            "drag_coefficient": 0.27,
            "rolling_resistance": 0.012,
            "steer_gain": 1.05,
        },
        "sensors": {
            "camera": {"enabled": True, "range_m": 120, "fov_deg": 120},
            "lidar": {"enabled": True, "range_m": 100},
            "radar": {"enabled": True, "range_m": 180},
        },
    },
]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for profile in PROFILES:
        profile["simulated"] = True
        profile["safety_boundary"] = (
            "Simulated vehicle profile. It has no connection to real vehicle actuators, "
            "CAN bus, OBD-II or ECU interfaces."
        )
        path = OUT / f"{profile['id']}.json"
        path.write_text(json.dumps(profile, indent=2) + "\n", encoding="utf-8")
        print(f"wrote {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
