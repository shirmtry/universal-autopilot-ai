"""Map library loader, lane graph and route representation."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Sequence

from .geometry import (
    Point,
    point_at_s,
    polyline_cumulative,
    polyline_length,
    project_point_to_polyline,
)

MAPS_DIR = Path(__file__).resolve().parents[1] / "maps"


@dataclass(frozen=True)
class Lane:
    id: str
    points: tuple[Point, ...]
    width: float
    speed_limit_mps: float
    predecessors: tuple[str, ...] = ()
    successors: tuple[str, ...] = ()

    @property
    def length(self) -> float:
        return polyline_length(self.points)

    def position(self, s: float) -> tuple[Point, float]:
        return point_at_s(self.points, s)


@dataclass(frozen=True)
class TrafficLight:
    id: str
    lanes: tuple[str, ...]
    green_s: float
    yellow_s: float
    red_s: float
    offset_s: float
    stop_line_offset_m: float = 1.5

    @property
    def cycle_s(self) -> float:
        return self.green_s + self.yellow_s + self.red_s

    def state_at(self, t: float) -> tuple[str, float]:
        phase = (t + self.offset_s) % self.cycle_s
        if phase < self.green_s:
            return "green", self.green_s - phase
        if phase < self.green_s + self.yellow_s:
            return "yellow", self.green_s + self.yellow_s - phase
        return "red", self.cycle_s - phase


@dataclass(frozen=True)
class MapData:
    id: str
    name: str
    description: str
    bounds: dict
    lanes: dict[str, Lane]
    intersections: tuple[dict, ...]
    traffic_lights: tuple[TrafficLight, ...]
    crosswalks: tuple[dict, ...]
    signs: tuple[dict, ...]
    spawn: dict
    default_route: tuple[str, ...]

    def light_for_lane(self, lane_id: str) -> TrafficLight | None:
        for light in self.traffic_lights:
            if lane_id in light.lanes:
                return light
        return None

    def to_geometry(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "bounds": self.bounds,
            "lanes": [
                {
                    "id": lane.id,
                    "points": [list(p) for p in lane.points],
                    "width": lane.width,
                    "speed_limit_kmh": round(lane.speed_limit_mps * 3.6, 1),
                }
                for lane in self.lanes.values()
            ],
            "intersections": list(self.intersections),
            "traffic_lights": [
                {
                    "id": light.id,
                    "lanes": list(light.lanes),
                    "cycle": {
                        "green": light.green_s,
                        "yellow": light.yellow_s,
                        "red": light.red_s,
                        "offset": light.offset_s,
                    },
                    "stop_line_offset_m": light.stop_line_offset_m,
                }
                for light in self.traffic_lights
            ],
            "crosswalks": list(self.crosswalks),
            "signs": list(self.signs),
            "default_route": list(self.default_route),
        }


@dataclass
class RouteSegment:
    lane_id: str
    start_s: float
    end_s: float
    speed_limit_mps: float

    @property
    def length(self) -> float:
        return self.end_s - self.start_s


@dataclass
class Route:
    lane_ids: tuple[str, ...]
    points: tuple[Point, ...]
    segments: tuple[RouteSegment, ...]
    cum: list[float] = field(default_factory=list)

    @property
    def length(self) -> float:
        return self.segments[-1].end_s if self.segments else 0.0

    def segment_at(self, s: float) -> RouteSegment:
        s = max(0.0, min(s, self.length))
        for seg in self.segments:
            if s <= seg.end_s + 1e-9:
                return seg
        return self.segments[-1]

    def point_at(self, s: float) -> tuple[Point, float]:
        return point_at_s(self.points, s)

    def project(self, point: Point) -> dict:
        return project_point_to_polyline(point, self.points)

    def lane_local_s(self, s: float) -> float:
        seg = self.segment_at(s)
        return min(max(s - seg.start_s, 0.0), seg.length)


def _lane_from_dict(raw: dict) -> Lane:
    return Lane(
        id=raw["id"],
        points=tuple((float(x), float(y)) for x, y in raw["points"]),
        width=float(raw["width"]),
        speed_limit_mps=float(raw["speed_limit"]) / 3.6,
        predecessors=tuple(raw.get("predecessors", [])),
        successors=tuple(raw.get("successors", [])),
    )


def _map_from_dict(raw: dict) -> MapData:
    lanes = {item["id"]: _lane_from_dict(item) for item in raw["lanes"]}
    lights = []
    for light in raw.get("traffic_lights", []):
        cycle = light["cycle"]
        lights.append(
            TrafficLight(
                id=light["id"],
                lanes=tuple(light["lanes"]),
                green_s=float(cycle["green"]),
                yellow_s=float(cycle["yellow"]),
                red_s=float(cycle["red"]),
                offset_s=float(cycle.get("offset", 0)),
                stop_line_offset_m=float(light.get("stop_line_offset", 1.5)),
            )
        )
    return MapData(
        id=raw["id"],
        name=raw["name"],
        description=raw.get("description", ""),
        bounds=raw["bounds"],
        lanes=lanes,
        intersections=tuple(raw.get("intersections", [])),
        traffic_lights=tuple(lights),
        crosswalks=tuple(raw.get("crosswalks", [])),
        signs=tuple(raw.get("signs", [])),
        spawn=raw.get("spawn", {}),
        default_route=tuple(raw.get("default_route", [])),
    )


@lru_cache(maxsize=32)
def load_map(map_id: str) -> MapData:
    path = MAPS_DIR / f"{map_id}.json"
    if not path.exists():
        raise FileNotFoundError(f"unknown map '{map_id}'")
    return _map_from_dict(json.loads(path.read_text(encoding="utf-8")))


@lru_cache(maxsize=1)
def list_maps() -> tuple[str, ...]:
    return tuple(sorted(p.stem for p in MAPS_DIR.glob("*.json")))


def build_route(map_data: MapData, lane_ids: Sequence[str]) -> Route:
    if not lane_ids:
        raise ValueError("route requires at least one lane")
    points: list[Point] = []
    segments: list[RouteSegment] = []
    cursor = 0.0
    for lane_id in lane_ids:
        lane = map_data.lanes.get(lane_id)
        if lane is None:
            raise ValueError(f"route references unknown lane '{lane_id}'")
        lane_points = list(lane.points)
        if points and lane_points and points[-1] == lane_points[0]:
            lane_points = lane_points[1:]
        for p in lane_points:
            if not points or points[-1] != p:
                points.append(p)
        lane_len = lane.length
        segments.append(RouteSegment(lane_id, cursor, cursor + lane_len, lane.speed_limit_mps))
        cursor += lane_len
    if len(points) < 2:
        raise ValueError("route degenerates to a single point")
    return Route(tuple(lane_ids), tuple(points), tuple(segments), polyline_cumulative(points))


def validate_lane_graph(map_data: MapData) -> list[str]:
    errors = []
    for lane in map_data.lanes.values():
        if lane.length < 1.0:
            errors.append(f"lane {lane.id} is too short")
        for succ in lane.successors:
            if succ not in map_data.lanes:
                errors.append(f"lane {lane.id} references missing successor {succ}")
    for lane_id in map_data.default_route:
        if lane_id not in map_data.lanes:
            errors.append(f"default route references missing lane {lane_id}")
    for light in map_data.traffic_lights:
        for lane_id in light.lanes:
            if lane_id not in map_data.lanes:
                errors.append(f"traffic light {light.id} references missing lane {lane_id}")
    return errors
