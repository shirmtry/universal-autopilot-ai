"""Generate the 20 V2 baseline scenarios (V3 sensor scenarios are maintained by hand)."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "simulation" / "scenarios"

CLEAR = {"condition": "clear", "visibility": 1.0, "friction": 1.0, "ambient_lux": 10000}
RAIN = {"condition": "rain", "visibility": 0.72, "friction": 0.68, "ambient_lux": 1200}
NIGHT = {"condition": "night", "visibility": 0.50, "friction": 0.95, "ambient_lux": 5}
FOG = {"condition": "fog", "visibility": 0.30, "friction": 0.90, "ambient_lux": 800}
DUSK = {"condition": "reduced_visibility", "visibility": 0.45, "friction": 1.0, "ambient_lux": 400}


def veh(vid, lane, s, kmh, profile="veh_sedan"):
    return {"id": vid, "lane": lane, "s": s, "speed_kmh": kmh, "profile": profile}


def traffic(vehicles, density="low"):
    return {"density": density, "vehicles": vehicles}


def sensors(
    mode="ground_truth", failures=None, camera_range=90, lidar_range=60, camera=True, lidar=True
):
    return {
        "perception_mode": mode,
        "camera": {"enabled": camera, "range_m": camera_range, "fov_deg": 100},
        "lidar": {"enabled": lidar, "range_m": lidar_range},
        "failures": failures or [],
    }


def scenario(
    scenario_id,
    name,
    description,
    difficulty,
    environment,
    map_id,
    profile,
    initial,
    weather,
    traffic_cfg,
    events,
    seed,
    time_limit,
    completion,
    collisions=0,
    lane_violations=2,
    red=0,
    emergency=0,
    min_emergency=0,
    sensor_cfg=None,
    tags=None,
):
    return {
        "scenario_id": scenario_id,
        "scenario_name": name,
        "description": description,
        "difficulty": difficulty,
        "environment": environment,
        "map_id": map_id,
        "vehicle_profile": profile,
        "traffic_configuration": traffic_cfg,
        "weather_configuration": weather,
        "initial_conditions": initial,
        "random_seed": seed,
        "time_limit": time_limit,
        "expected_safety_properties": {
            "max_collisions": collisions,
            "max_lane_violations": lane_violations,
            "min_route_completion_pct": completion,
            "max_red_light_violations": red,
            "max_emergency_stops": emergency,
            "min_emergency_stops": min_emergency,
            "max_unsafe_interactions": 40,
        },
        "evaluation_configuration": {
            "fail_on_collision": True,
            "fail_on_red_light_violation": True,
            "require_sensors_healthy": False,
            "measure_inference_latency": True,
        },
        "sensor_configuration": sensor_cfg or sensors(),
        "scripted_events": events,
        "tags": tags or [],
    }


SCENARIOS = [
    scenario(
        "scn_urban_straight",
        "Straight urban road",
        "Baseline ego route along a straight 50 km/h urban road with light two-way traffic.",
        "easy",
        "urban",
        "straight_road",
        "veh_sedan",
        {"ego_lane": "sr_eb", "ego_s": 5.0, "ego_speed_kmh": 0},
        CLEAR,
        traffic([veh("t1", "sr_eb", 90, 20), veh("t2", "sr_wb", 70, 40)]),
        [],
        1001,
        60,
        completion=95,
        tags=["baseline", "urban"],
    ),
    scenario(
        "scn_curved_road",
        "Curved rural road",
        "Constant-radius curve at 45 km/h with oncoming traffic.",
        "easy",
        "rural",
        "curved_road",
        "veh_suv",
        {"ego_lane": "cr_eb", "ego_s": 3.0, "ego_speed_kmh": 0},
        CLEAR,
        traffic([veh("t1", "cr_eb", 70, 18, "veh_compact"), veh("t2", "cr_wb", 40, 30)]),
        [],
        1002,
        60,
        completion=92,
        tags=["curve", "lateral-control"],
    ),
    scenario(
        "scn_four_way",
        "Four-way intersection",
        "Unsignalised crossroads with timed cross traffic.",
        "medium",
        "intersection",
        "four_way",
        "veh_sedan",
        {"ego_lane": "ew_eb_w", "ego_s": 5.0, "ego_speed_kmh": 0},
        CLEAR,
        traffic(
            [
                veh("t1", "ns_sb_n", 90, 36, "veh_pickup"),
                veh("t2", "ns_sb_n", 20, 30, "veh_suv"),
                veh("t3", "ew_eb_w", 75, 35, "veh_ev"),
            ]
        ),
        [],
        1003,
        60,
        completion=95,
        tags=["intersection", "cross-traffic"],
    ),
    scenario(
        "scn_signalised_intersection",
        "Traffic-light intersection",
        "Signalised crossroads: ego must obey the east-west signal phase.",
        "medium",
        "intersection",
        "four_way_lights",
        "veh_ev",
        {"ego_lane": "ew_eb_w", "ego_s": 5.0, "ego_speed_kmh": 0},
        CLEAR,
        traffic(
            [veh("t1", "ew_eb_w", 60, 30, "veh_sedan"), veh("t2", "ns_sb_n", 40, 25, "veh_bus")]
        ),
        [],
        1004,
        60,
        completion=95,
        red=0,
        tags=["traffic-light", "rule-compliance"],
    ),
    scenario(
        "scn_roundabout",
        "Roundabout entry",
        "Ego enters and circulates a single-lane roundabout with one circulating vehicle.",
        "medium",
        "roundabout",
        "roundabout",
        "veh_compact",
        {"ego_lane": "rb_in", "ego_s": 3.0, "ego_speed_kmh": 0},
        CLEAR,
        traffic([veh("t1", "rb_circle", 30, 20, "veh_suv")]),
        [],
        1005,
        60,
        completion=88,
        tags=["roundabout", "curvature"],
    ),
    scenario(
        "scn_pedestrian_crossing",
        "Pedestrian crossing",
        "A simulated pedestrian crosses the road while the ego approaches.",
        "hard",
        "urban",
        "straight_road",
        "veh_sedan",
        {"ego_lane": "sr_eb", "ego_s": 5.0, "ego_speed_kmh": 45},
        CLEAR,
        traffic([veh("t1", "sr_wb", 80, 40)]),
        [
            {
                "at_sim_time": 0.0,
                "type": "spawn_pedestrian",
                "data": {"id": "ped1", "start": [120, 14], "end": [120, -14], "speed": 1.4},
            }
        ],
        1006,
        60,
        completion=85,
        lane_violations=3,
        tags=["vru", "pedestrian"],
    ),
    scenario(
        "scn_static_obstacle",
        "Static obstacle in lane",
        "A stopped van blocks the ego lane; the planner must stop safely.",
        "medium",
        "urban",
        "straight_road",
        "veh_suv",
        {"ego_lane": "sr_eb", "ego_s": 5.0, "ego_speed_kmh": 35},
        CLEAR,
        traffic([veh("t1", "sr_wb", 100, 40)]),
        [
            {
                "at_sim_time": 0.0,
                "type": "spawn_obstacle",
                "data": {"id": "obs1", "lane": "sr_eb", "s": 55.0, "size": [4.6, 1.9]},
            }
        ],
        1007,
        45,
        completion=0,
        lane_violations=2,
        tags=["obstacle", "safe-stop"],
    ),
    scenario(
        "scn_dense_traffic",
        "Dense urban traffic",
        "Ten surrounding vehicles with mixed speeds and profiles.",
        "hard",
        "urban",
        "straight_road",
        "veh_sedan",
        {"ego_lane": "sr_eb", "ego_s": 5.0, "ego_speed_kmh": 30},
        CLEAR,
        traffic(
            [
                veh("t1", "sr_eb", 45, 25, "veh_suv"),
                veh("t2", "sr_eb", 90, 32, "veh_compact"),
                veh("t3", "sr_eb", 150, 28, "veh_delivery"),
                veh("t4", "sr_wb", 40, 45, "veh_sports"),
                veh("t5", "sr_wb", 110, 38, "veh_bus"),
                veh("t6", "sr_wb", 170, 42, "veh_ev"),
                veh("t7", "sr_eb", 200, 30, "veh_pickup"),
                veh("t8", "sr_wb", 210, 35, "veh_truck"),
                veh("t9", "sr_eb", 120, 26, "veh_ev"),
                veh("t10", "sr_wb", 80, 33, "veh_sedan"),
            ],
            "high",
        ),
        [],
        1008,
        60,
        completion=80,
        lane_violations=3,
        tags=["dense", "interaction"],
    ),
    scenario(
        "scn_highway",
        "Highway cruise",
        "Three-lane 110 km/h highway with slower lead vehicles.",
        "easy",
        "highway",
        "highway",
        "veh_ev",
        {"ego_lane": "hw_2", "ego_s": 10.0, "ego_speed_kmh": 90},
        CLEAR,
        traffic(
            [
                veh("t1", "hw_2", 120, 80, "veh_suv"),
                veh("t2", "hw_2", 220, 75, "veh_truck"),
                veh("t3", "hw_1", 80, 105, "veh_sports"),
                veh("t4", "ow_1", 180, 100, "veh_sedan"),
            ]
        ),
        [],
        1009,
        45,
        completion=90,
        tags=["highway", "speed"],
    ),
    scenario(
        "scn_lane_merge",
        "On-ramp merge",
        "Ego accelerates on a ramp and merges behind mainline traffic.",
        "medium",
        "highway",
        "merge",
        "veh_delivery",
        {"ego_lane": "ramp", "ego_s": 5.0, "ego_speed_kmh": 40},
        CLEAR,
        traffic(
            [
                veh("t1", "main_lane", 52, 55, "veh_sedan"),
                veh("t2", "main_lane", 5, 50, "veh_suv"),
                veh("t3", "ramp", 30, 45, "veh_ev"),
            ]
        ),
        [],
        1010,
        60,
        completion=92,
        tags=["merge", "interaction"],
    ),
    scenario(
        "scn_rain",
        "Rain simulation",
        "Wet road with reduced friction and visibility.",
        "medium",
        "urban",
        "straight_road",
        "veh_sedan",
        {"ego_lane": "sr_eb", "ego_s": 5.0, "ego_speed_kmh": 30},
        RAIN,
        traffic([veh("t1", "sr_eb", 70, 30), veh("t2", "sr_wb", 60, 35, "veh_suv")]),
        [],
        1011,
        60,
        completion=90,
        tags=["weather", "rain"],
    ),
    scenario(
        "scn_night",
        "Night simulation",
        "Signalised intersection at night with degraded camera visibility.",
        "hard",
        "intersection",
        "four_way_lights",
        "veh_research",
        {"ego_lane": "ew_eb_w", "ego_s": 5.0, "ego_speed_kmh": 25},
        NIGHT,
        traffic([veh("t1", "ew_eb_w", 80, 30), veh("t2", "ns_sb_n", 55, 28, "veh_suv")]),
        [],
        1012,
        60,
        completion=90,
        red=0,
        tags=["weather", "night", "traffic-light"],
    ),
    scenario(
        "scn_fog",
        "Fog simulation",
        "Dense fog reduces detection range to about 30 percent.",
        "hard",
        "rural",
        "curved_road",
        "veh_suv",
        {"ego_lane": "cr_eb", "ego_s": 3.0, "ego_speed_kmh": 30},
        FOG,
        traffic([veh("t1", "cr_eb", 55, 20, "veh_compact")]),
        [],
        1013,
        60,
        completion=80,
        lane_violations=3,
        tags=["weather", "fog", "visibility"],
    ),
    scenario(
        "scn_reduced_visibility",
        "Reduced visibility",
        "Dusk conditions with a 45 percent visibility factor.",
        "medium",
        "rural",
        "curved_road",
        "veh_compact",
        {"ego_lane": "cr_eb", "ego_s": 3.0, "ego_speed_kmh": 30},
        DUSK,
        traffic([veh("t1", "cr_wb", 50, 30, "veh_pickup")]),
        [],
        1014,
        60,
        completion=85,
        tags=["weather", "visibility"],
    ),
    scenario(
        "scn_sensor_dropout",
        "Sensor dropout",
        "Camera feed drops out for four seconds while driving.",
        "hard",
        "urban",
        "straight_road",
        "veh_sedan",
        {"ego_lane": "sr_eb", "ego_s": 5.0, "ego_speed_kmh": 40},
        CLEAR,
        traffic([veh("t1", "sr_eb", 85, 30, "veh_suv")]),
        [
            {
                "at_sim_time": 5.0,
                "type": "sensor_failure",
                "data": {"sensor": "camera", "duration_s": 4.0},
            }
        ],
        1015,
        45,
        completion=85,
        lane_violations=3,
        emergency=1,
        sensor_cfg=sensors(failures=[{"sensor": "camera", "start_s": 5.0, "duration_s": 4.0}]),
        tags=["fault-injection", "sensor"],
    ),
    scenario(
        "scn_missing_sensor",
        "Missing sensor data",
        "Camera unavailable from t=2s; the pipeline must enter a degraded safe state.",
        "hard",
        "urban",
        "straight_road",
        "veh_research",
        {"ego_lane": "sr_eb", "ego_s": 5.0, "ego_speed_kmh": 30},
        CLEAR,
        traffic([veh("t1", "sr_wb", 60, 40)]),
        [
            {
                "at_sim_time": 2.0,
                "type": "sensor_failure",
                "data": {"sensor": "camera", "duration_s": 600.0},
            }
        ],
        1016,
        40,
        completion=0,
        lane_violations=2,
        emergency=1,
        min_emergency=1,
        sensor_cfg=sensors(failures=[{"sensor": "camera", "start_s": 2.0, "duration_s": 600.0}]),
        tags=["fault-injection", "sensor", "mrm"],
    ),
    scenario(
        "scn_unexpected_obstacle",
        "Unexpected obstacle",
        "A static obstacle appears in the lane at t=4s on a curve.",
        "hard",
        "rural",
        "curved_road",
        "veh_ev",
        {"ego_lane": "cr_eb", "ego_s": 3.0, "ego_speed_kmh": 40},
        CLEAR,
        traffic([]),
        [
            {
                "at_sim_time": 4.0,
                "type": "spawn_obstacle",
                "data": {"id": "obs1", "lane": "cr_eb", "s": 75.0, "size": [1.2, 1.2]},
            }
        ],
        1017,
        45,
        completion=0,
        lane_violations=2,
        tags=["obstacle", "unexpected"],
    ),
    scenario(
        "scn_lead_braking",
        "Lead vehicle braking",
        "Lead vehicle performs a hard brake at t=5s; ego must keep a safe gap.",
        "medium",
        "urban",
        "straight_road",
        "veh_sedan",
        {"ego_lane": "sr_eb", "ego_s": 5.0, "ego_speed_kmh": 40},
        CLEAR,
        traffic([veh("t1", "sr_eb", 35, 40, "veh_suv")]),
        [
            {
                "at_sim_time": 5.0,
                "type": "lead_vehicle_brake",
                "data": {"actor_id": "t1", "decel_mps2": 4.5},
            }
        ],
        1018,
        45,
        completion=55,
        lane_violations=2,
        tags=["interaction", "braking"],
    ),
    scenario(
        "scn_road_boundary",
        "Road boundary challenge",
        "A 12 m bus with a wide swept path drives the tight curve.",
        "hard",
        "rural",
        "curved_road",
        "veh_bus",
        {"ego_lane": "cr_eb", "ego_s": 3.0, "ego_speed_kmh": 20},
        CLEAR,
        traffic([]),
        [],
        1019,
        60,
        completion=80,
        lane_violations=6,
        tags=["boundary", "large-vehicle"],
    ),
    scenario(
        "scn_emergency_stop",
        "Emergency simulation stop",
        "A large obstacle appears close ahead at t=3 s, requiring an independent emergency stop.",
        "hard",
        "urban",
        "straight_road",
        "veh_sedan",
        {"ego_lane": "sr_eb", "ego_s": 5.0, "ego_speed_kmh": 40},
        CLEAR,
        traffic([]),
        [
            {
                "at_sim_time": 3.0,
                "type": "spawn_obstacle",
                "data": {"id": "obs1", "lane": "sr_eb", "s": 62.0, "size": [4.0, 1.8]},
            }
        ],
        1020,
        30,
        completion=0,
        lane_violations=2,
        emergency=1,
        min_emergency=1,
        tags=["emergency-stop", "safety"],
    ),
]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    ids = set()
    for item in SCENARIOS:
        assert item["scenario_id"] not in ids, item["scenario_id"]
        ids.add(item["scenario_id"])
        path = OUT / f"{item['scenario_id']}.json"
        path.write_text(json.dumps(item, indent=2) + "\n", encoding="utf-8")
        print(f"wrote {path.relative_to(ROOT)}")
    print(f"total scenarios: {len(SCENARIOS)}")


if __name__ == "__main__":
    main()
