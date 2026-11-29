"""Deterministic local-simulator world: actors, weather, signals and sensor health."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from .dynamics import VehicleState
from .geometry import Point, dist
from .maps import MapData, Route, build_route
from .profiles import VehicleProfile, load_profile

PALETTE = (
    "#38bdf8",
    "#22d3ee",
    "#818cf8",
    "#a78bfa",
    "#34d399",
    "#fbbf24",
    "#fb7185",
    "#f472b6",
    "#94a3b8",
    "#60a5fa",
)


@dataclass
class Actor:
    id: str
    kind: str
    x: float
    y: float
    heading: float
    speed: float
    length: float
    width: float
    profile_id: str | None = None
    lane_id: str | None = None
    lane_s: float = 0.0
    path: tuple[Point, Point] | None = None
    path_s: float = 0.0
    path_length: float = 0.0
    color: str = "#94a3b8"
    brake_decel: float = 0.0
    cruise_speed_mps: float = 0.0
    resume_at: float | None = None
    static: bool = False
    alive: bool = True

    def to_dict(self) -> dict:
        out = {
            "id": self.id,
            "kind": self.kind,
            "x": round(self.x, 3),
            "y": round(self.y, 3),
            "heading": round(self.heading, 4),
            "speed_mps": round(self.speed, 3),
            "speed_kmh": round(self.speed * 3.6, 1),
            "length": self.length,
            "width": self.width,
            "profile_id": self.profile_id,
            "lane_id": self.lane_id,
            "lane_s": round(self.lane_s, 2),
            "color": self.color,
            "static": self.static,
        }
        return out


@dataclass
class EgoVehicle:
    profile: VehicleProfile
    state: VehicleState
    lane_id: str
    lane_s: float
    route_s: float
    distance_travelled: float = 0.0


@dataclass
class World:
    map_data: MapData
    scenario: dict
    ego: EgoVehicle
    route: Route
    seed: int
    weather: dict
    actors: dict[str, Actor] = field(default_factory=dict)
    sensor_failures: list[dict] = field(default_factory=list)
    sensor_health: dict[str, dict] = field(default_factory=dict)
    event_log: list[dict] = field(default_factory=list)
    sim_time: float = 0.0
    tick: int = 0
    _fired: set[int] = field(default_factory=set)
    _events: list[dict] = field(default_factory=list)

    @classmethod
    def create(cls, scenario: dict, map_data: MapData, ego_profile: VehicleProfile) -> "World":
        initial = scenario["initial_conditions"]
        lane_id = initial.get("ego_lane", map_data.spawn.get("ego_lane"))
        lane_s = float(initial.get("ego_s", map_data.spawn.get("ego_s", 0.0)))
        route_lanes = list(initial.get("ego_route") or map_data.default_route or [lane_id])
        if route_lanes[0] != lane_id:
            route_lanes.insert(0, lane_id)
        try:
            route = build_route(map_data, route_lanes)
        except ValueError:
            route = build_route(map_data, [lane_id])
        lane = map_data.lanes[lane_id]
        pos, heading = lane.position(lane_s)
        speed = float(initial.get("ego_speed_kmh", 0.0)) / 3.6
        ego = EgoVehicle(
            profile=ego_profile,
            state=VehicleState(x=pos[0], y=pos[1], heading=heading, speed=speed),
            lane_id=lane_id,
            lane_s=lane_s,
            route_s=lane_s,
        )
        world = cls(
            map_data=map_data,
            scenario=scenario,
            ego=ego,
            route=route,
            seed=int(scenario["random_seed"]),
            weather=scenario["weather_configuration"],
        )
        world._events = sorted(scenario.get("scripted_events", []), key=lambda e: e["at_sim_time"])
        for failure in scenario.get("sensor_configuration", {}).get("failures", []):
            world.sensor_failures.append(
                {
                    "sensor": failure.get("sensor", "camera"),
                    "start_s": float(failure.get("start_s", 0.0)),
                    "duration_s": float(failure.get("duration_s", 1.0)),
                    "source": "scenario_configuration",
                }
            )
        world._spawn_traffic()
        world._refresh_sensor_health()
        return world

    def _spawn_traffic(self) -> None:
        vehicles = self.scenario.get("traffic_configuration", {}).get("vehicles", [])
        for index, item in enumerate(vehicles):
            lane = self.map_data.lanes.get(item["lane"])
            if lane is None:
                continue
            s = min(max(float(item["s"]), 0.0), lane.length)
            profile = load_profile(item.get("profile", "veh_sedan"))
            pos, heading = lane.position(s)
            actor_id = str(item["id"])
            self.actors[actor_id] = Actor(
                id=actor_id,
                kind="vehicle",
                x=pos[0],
                y=pos[1],
                heading=heading,
                speed=float(item.get("speed_kmh", 30.0)) / 3.6,
                length=profile.length,
                width=profile.width,
                profile_id=profile.id,
                lane_id=lane.id,
                lane_s=s,
                color=PALETTE[index % len(PALETTE)],
            )

    def scenario_perception_mode(self) -> str:
        return self.scenario.get("sensor_configuration", {}).get("perception_mode", "ground_truth")

    def sensor_enabled(self, sensor: str) -> bool:
        cfg = self.scenario.get("sensor_configuration", {}).get(sensor, {})
        return bool(cfg.get("enabled", True))

    def _refresh_sensor_health(self) -> None:
        health = {}
        for sensor in ("camera", "lidar", "radar"):
            enabled = (
                self.sensor_enabled(sensor)
                if sensor != "radar"
                else bool(
                    self.scenario.get("sensor_configuration", {})
                    .get("radar", {})
                    .get("enabled", False)
                )
            )
            active_failure = next(
                (
                    f
                    for f in self.sensor_failures
                    if f["sensor"] == sensor
                    and f["start_s"] <= self.sim_time < f["start_s"] + f["duration_s"]
                ),
                None,
            )
            health[sensor] = {
                "enabled": enabled,
                "healthy": enabled and active_failure is None,
                "failure": active_failure["source"] if active_failure else None,
            }
        self.sensor_health = health

    def sensor_health_snapshot(self) -> dict:
        return {k: dict(v) for k, v in self.sensor_health.items()}

    def signals(self) -> list[dict]:
        out = []
        for light in self.map_data.traffic_lights:
            state, remaining = light.state_at(self.sim_time)
            out.append(
                {
                    "id": light.id,
                    "state": state,
                    "remaining_s": round(remaining, 2),
                    "lanes": list(light.lanes),
                    "position": self._light_position(light),
                }
            )
        return out

    def _light_position(self, light) -> list[float]:
        lane = self.map_data.lanes.get(light.lanes[0])
        if lane is None:
            return [0.0, 0.0]
        pos, _ = lane.position(max(0.0, lane.length - light.stop_line_offset_m - 1.0))
        return [round(pos[0], 2), round(pos[1], 2)]

    def signal_for_lane(self, lane_id: str) -> dict | None:
        light = self.map_data.light_for_lane(lane_id)
        if light is None:
            return None
        state, remaining = light.state_at(self.sim_time)
        return {
            "light_id": light.id,
            "state": state,
            "remaining_s": round(remaining, 2),
            "lanes": list(light.lanes),
        }

    def apply_scripted_events(self) -> list[dict]:
        fired = []
        for index, event in enumerate(self._events):
            if index in self._fired or self.sim_time + 1e-9 < float(event["at_sim_time"]):
                continue
            self._fired.add(index)
            fired.append(self._apply_event(event))
        return fired

    def _apply_event(self, event: dict) -> dict:
        event_type = event["type"]
        data = event.get("data", {})
        record = {"t": round(self.sim_time, 2), "type": event_type, "data": data}
        if event_type == "spawn_pedestrian":
            start = (float(data["start"][0]), float(data["start"][1]))
            end = (float(data["end"][0]), float(data["end"][1]))
            self.actors[str(data["id"])] = Actor(
                id=str(data["id"]),
                kind="pedestrian",
                x=start[0],
                y=start[1],
                heading=math.atan2(end[1] - start[1], end[0] - start[0]),
                speed=float(data.get("speed", 1.3)),
                length=0.5,
                width=0.5,
                path=(start, end),
                path_s=0.0,
                path_length=dist(start, end),
                color="#f472b6",
            )
        elif event_type == "spawn_obstacle":
            lane = self.map_data.lanes[data["lane"]]
            s = float(data["s"])
            pos, heading = lane.position(s)
            size = data.get("size", [1.5, 1.5])
            self.actors[str(data["id"])] = Actor(
                id=str(data["id"]),
                kind="obstacle",
                x=pos[0],
                y=pos[1],
                heading=heading,
                speed=0.0,
                length=float(size[0]),
                width=float(size[1]),
                lane_id=lane.id,
                lane_s=s,
                color="#fb7185",
                static=True,
            )
        elif event_type == "lead_vehicle_brake":
            actor = self.actors.get(str(data["actor_id"]))
            if actor:
                actor.brake_decel = float(data.get("decel_mps2", 4.0))
                actor.cruise_speed_mps = actor.speed
                actor.resume_at = self.sim_time + float(data.get("duration_s", 3.0))
        elif event_type == "sensor_failure":
            self.sensor_failures.append(
                {
                    "sensor": data.get("sensor", "camera"),
                    "start_s": self.sim_time,
                    "duration_s": float(data.get("duration_s", 3.0)),
                    "source": "scripted_event",
                }
            )
        self.event_log.append(record)
        return record

    def update_actors(self, dt: float) -> None:
        for actor in self.actors.values():
            if actor.static or not actor.alive:
                continue
            if actor.kind == "pedestrian":
                actor.path_s = min(actor.path_s + actor.speed * dt, actor.path_length)
                if actor.path and actor.path_length > 0:
                    t = actor.path_s / actor.path_length
                    start, end = actor.path
                    actor.x = start[0] + (end[0] - start[0]) * t
                    actor.y = start[1] + (end[1] - start[1]) * t
                continue
            if actor.brake_decel > 0:
                actor.speed = max(0.0, actor.speed - actor.brake_decel * dt)
                if actor.speed <= 0.0:
                    actor.brake_decel = 0.0
            elif actor.resume_at is not None and self.sim_time >= actor.resume_at:
                actor.speed = min(actor.cruise_speed_mps, actor.speed + 2.2 * dt)
                if actor.speed >= actor.cruise_speed_mps - 1e-6:
                    actor.resume_at = None
            lane = self.map_data.lanes[actor.lane_id]
            actor.lane_s += actor.speed * dt
            guard = 0
            while actor.lane_s > lane.length and guard < 8:
                guard += 1
                overflow = actor.lane_s - lane.length
                if not lane.successors:
                    # Background traffic leaves the map at a dead end instead of
                    # parking on the ego route and blocking the final metres.
                    actor.alive = False
                    break
                lane = self.map_data.lanes[lane.successors[0]]
                actor.lane_id = lane.id
                actor.lane_s = overflow
            if not actor.alive:
                continue
            pos, heading = lane.position(min(actor.lane_s, lane.length))
            actor.x, actor.y, actor.heading = pos[0], pos[1], heading

    def roadside_density(self) -> str:
        return self.scenario.get("traffic_configuration", {}).get("density", "low")


def load_world_profile(profile_id: str) -> VehicleProfile:
    return load_profile(profile_id)
