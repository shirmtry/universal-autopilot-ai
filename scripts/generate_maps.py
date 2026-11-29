"""Generate the JSON map library used by the local simulator.

Run from the repository root:  python scripts/generate_maps.py
The output is committed so the simulator never needs the generator at runtime.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "simulation" / "maps"


def lane(lane_id, points, *, speed=50, width=3.5, pred=None, succ=None):
    return {
        "id": lane_id,
        "points": [[round(x, 3), round(y, 3)] for x, y in points],
        "width": width,
        "speed_limit": speed,
        "predecessors": pred or [],
        "successors": succ or [],
    }


def arc(cx, cy, radius, start_deg, end_deg, steps):
    return [
        (
            cx
            + radius * math.cos(math.radians(start_deg + (end_deg - start_deg) * i / (steps - 1))),
            cy
            + radius * math.sin(math.radians(start_deg + (end_deg - start_deg) * i / (steps - 1))),
        )
        for i in range(steps)
    ]


def write_map(data):
    path = OUT / f"{data['id']}.json"
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {path.relative_to(ROOT)} ({len(data['lanes'])} lanes)")


def straight_road():
    return {
        "id": "straight_road",
        "name": "Straight urban road",
        "description": "Two-way straight urban road with a marked pedestrian crossing.",
        "bounds": {"min_x": -30, "min_y": -30, "max_x": 235, "max_y": 30},
        "lanes": [
            lane("sr_eb", [(-20, -3.5), (220, -3.5)], speed=50),
            lane("sr_wb", [(220, 3.5), (-20, 3.5)], speed=50),
        ],
        "intersections": [],
        "traffic_lights": [],
        "crosswalks": [
            {
                "id": "cw_straight",
                "center": [120, 0],
                "size": [4.5, 9.0],
                "heading": 0,
                "lanes": ["sr_eb", "sr_wb"],
            }
        ],
        "signs": [
            {
                "id": "sign_50_a",
                "type": "speed_limit",
                "value": 50,
                "position": [25, 6.5],
                "heading": 0,
            },
            {
                "id": "sign_crossing",
                "type": "pedestrian_crossing",
                "value": None,
                "position": [110, 6.5],
                "heading": 0,
            },
        ],
        "spawn": {"ego_lane": "sr_eb", "ego_s": 5.0},
        "default_route": ["sr_eb"],
    }


def curved_road():
    pts = arc(0, 0, 48, 180, 350, 36)
    oncoming = list(reversed(arc(0, 0, 51.5, 180, 350, 36)))
    return {
        "id": "curved_road",
        "name": "Curved rural road",
        "description": "Single carriageway with a long constant-radius curve.",
        "bounds": {"min_x": -60, "min_y": -65, "max_x": 65, "max_y": 25},
        "lanes": [
            lane("cr_eb", pts, speed=45),
            lane("cr_wb", oncoming, speed=45),
        ],
        "intersections": [],
        "traffic_lights": [],
        "crosswalks": [],
        "signs": [
            {
                "id": "sign_curve",
                "type": "curve_warning",
                "value": 45,
                "position": [-52, 6],
                "heading": 1.57,
            },
        ],
        "spawn": {"ego_lane": "cr_eb", "ego_s": 3.0},
        "default_route": ["cr_eb"],
    }


def four_way(lights: bool):
    map_id = "four_way_lights" if lights else "four_way"
    lanes = [
        lane("ew_eb_w", [(-140, -3.5), (-8, -3.5)], succ=["ew_eb_m"]),
        lane("ew_eb_m", [(-8, -3.5), (8, -3.5)], pred=["ew_eb_w"], succ=["ew_eb_e"]),
        lane("ew_eb_e", [(8, -3.5), (140, -3.5)], pred=["ew_eb_m"]),
        lane("ew_wb_e", [(140, 3.5), (8, 3.5)], succ=["ew_wb_m"]),
        lane("ew_wb_m", [(8, 3.5), (-8, 3.5)], pred=["ew_wb_e"], succ=["ew_wb_w"]),
        lane("ew_wb_w", [(-8, 3.5), (-140, 3.5)], pred=["ew_wb_m"]),
        lane("ns_sb_n", [(-3.5, 140), (-3.5, 8)], succ=["ns_sb_m"]),
        lane("ns_sb_m", [(-3.5, 8), (-3.5, -8)], pred=["ns_sb_n"], succ=["ns_sb_s"]),
        lane("ns_sb_s", [(-3.5, -8), (-3.5, -140)], pred=["ns_sb_m"]),
        lane("ns_nb_s", [(3.5, -140), (3.5, -8)], succ=["ns_nb_m"]),
        lane("ns_nb_m", [(3.5, -8), (3.5, 8)], pred=["ns_nb_s"], succ=["ns_nb_n"]),
        lane("ns_nb_n", [(3.5, 8), (3.5, 140)], pred=["ns_nb_m"]),
    ]
    crosswalks = [
        {"id": "cw_west", "center": [-11, 0], "size": [4, 9], "heading": 0, "lanes": ["ew_eb_w"]},
        {"id": "cw_east", "center": [11, 0], "size": [4, 9], "heading": 0, "lanes": ["ew_wb_e"]},
        {"id": "cw_north", "center": [0, 11], "size": [9, 4], "heading": 0, "lanes": ["ns_sb_n"]},
        {"id": "cw_south", "center": [0, -11], "size": [9, 4], "heading": 0, "lanes": ["ns_nb_s"]},
    ]
    tl = []
    if lights:
        tl = [
            {
                "id": "tl_ew",
                "lanes": ["ew_eb_w", "ew_wb_e"],
                "stop_line_offset": 1.5,
                "cycle": {"green": 13, "yellow": 3, "red": 14, "offset": 0},
            },
            {
                "id": "tl_ns",
                "lanes": ["ns_sb_n", "ns_nb_s"],
                "stop_line_offset": 1.5,
                "cycle": {"green": 12, "yellow": 3, "red": 15, "offset": 15},
            },
        ]
    return {
        "id": map_id,
        "name": "Signalised four-way intersection"
        if lights
        else "Unsignalised four-way intersection",
        "description": "Cross intersection with two lanes per direction.",
        "bounds": {"min_x": -160, "min_y": -160, "max_x": 160, "max_y": 160},
        "lanes": lanes,
        "intersections": [{"id": "box_center", "center": [0, 0], "size": [16, 16]}],
        "traffic_lights": tl,
        "crosswalks": crosswalks,
        "signs": [
            {
                "id": "sign_50_w",
                "type": "speed_limit",
                "value": 50,
                "position": [-60, 6.5],
                "heading": 0,
            },
        ],
        "spawn": {"ego_lane": "ew_eb_w", "ego_s": 5.0},
        "default_route": ["ew_eb_w", "ew_eb_m", "ew_eb_e"],
    }


def roundabout():
    circle = arc(0, 0, 16, 180, 360, 37)
    return {
        "id": "roundabout",
        "name": "Single-lane roundabout",
        "description": "Four-arm roundabout with a counter-clockwise circulating lane.",
        "bounds": {"min_x": -100, "min_y": -100, "max_x": 100, "max_y": 100},
        "lanes": [
            lane(
                "rb_in",
                [(-70, -3.5), (-40, -3.5), (-24, -2.5), (-18, -1.0), (-16, 0)],
                speed=35,
                succ=["rb_circle"],
            ),
            lane("rb_circle", circle, speed=30, pred=["rb_in"], succ=["rb_out"]),
            lane(
                "rb_out",
                [(16, 0), (22, -1.5), (30, -3.0), (45, -3.5), (90, -3.5)],
                speed=35,
                pred=["rb_circle"],
            ),
            lane("rb_e_in", [(70, 3.5), (40, 3.5), (24, 2.5), (18, 1.0), (16, 0)], speed=35),
            lane("rb_w_out", [(-16, 0), (-22, 1.5), (-30, 3.0), (-45, 3.5), (-90, 3.5)], speed=35),
            lane("rb_n_in", [(3.5, 70), (3.5, 40), (2.5, 24), (1.0, 18), (0, 16)], speed=35),
            lane(
                "rb_s_out", [(0, -16), (-1.5, -22), (-3.0, -30), (-3.5, -45), (-3.5, -90)], speed=35
            ),
        ],
        "intersections": [{"id": "circle", "center": [0, 0], "size": [36, 36]}],
        "traffic_lights": [],
        "crosswalks": [],
        "signs": [
            {
                "id": "sign_yield",
                "type": "yield",
                "value": None,
                "position": [-28, 2],
                "heading": 1.57,
            },
        ],
        "spawn": {"ego_lane": "rb_in", "ego_s": 3.0},
        "default_route": ["rb_in", "rb_circle", "rb_out"],
    }


def highway():
    lanes = []
    for idx, y in enumerate((-3.5, -7.0, -10.5), start=1):
        lanes.append(lane(f"hw_{idx}", [(-30, y), (450, y)], speed=110))
    for idx, y in enumerate((3.5, 7.0, 10.5), start=1):
        lanes.append(lane(f"ow_{idx}", [(450, y), (-30, y)], speed=110))
    return {
        "id": "highway",
        "name": "Three-lane highway",
        "description": "Three lanes per direction with a 110 km/h simulated limit.",
        "bounds": {"min_x": -40, "min_y": -40, "max_x": 460, "max_y": 40},
        "lanes": lanes,
        "intersections": [],
        "traffic_lights": [],
        "crosswalks": [],
        "signs": [
            {
                "id": "sign_110",
                "type": "speed_limit",
                "value": 110,
                "position": [20, 14],
                "heading": 0,
            },
        ],
        "spawn": {"ego_lane": "hw_2", "ego_s": 10.0},
        "default_route": ["hw_2"],
    }


def merge():
    return {
        "id": "merge",
        "name": "Highway on-ramp merge",
        "description": "Acceleration ramp merging into the main carriageway.",
        "bounds": {"min_x": -60, "min_y": -40, "max_x": 240, "max_y": 40},
        "lanes": [
            lane(
                "main_lane",
                [(-30, -3.5), (0, -3.5), (30, -3.5), (58, -3.5)],
                speed=80,
                succ=["merge_lane", "ramp"],
            ),
            lane(
                "ramp",
                [
                    (-40, -26),
                    (-20, -24),
                    (0, -20),
                    (18, -15),
                    (32, -10),
                    (44, -6),
                    (52, -3.5),
                    (60, -3.5),
                ],
                speed=60,
                succ=["merge_lane"],
            ),
            lane(
                "merge_lane",
                [(60, -3.5), (90, -3.5), (150, -3.5), (220, -3.5)],
                speed=80,
                pred=["main_lane", "ramp"],
            ),
            lane("main_opp", [(220, 3.5), (58, 3.5), (-30, 3.5)], speed=80),
        ],
        "intersections": [],
        "traffic_lights": [],
        "crosswalks": [],
        "signs": [
            {
                "id": "sign_merge",
                "type": "merge",
                "value": None,
                "position": [0, -28],
                "heading": 0.3,
            },
        ],
        "spawn": {"ego_lane": "ramp", "ego_s": 5.0},
        "default_route": ["ramp", "merge_lane"],
    }


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for data in (
        straight_road(),
        curved_road(),
        four_way(False),
        four_way(True),
        roundabout(),
        highway(),
        merge(),
    ):
        write_map(data)


if __name__ == "__main__":
    main()
