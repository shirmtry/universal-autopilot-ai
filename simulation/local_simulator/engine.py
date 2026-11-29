"""Physics engine for the local simulator (simulation-only, no real-vehicle I/O)."""

from __future__ import annotations

from dataclasses import dataclass

from .dynamics import ControlCommand, VehicleState, step_vehicle, validate_timestep
from .geometry import obb_overlap, project_point_to_polyline
from .maps import MapData, Route
from .profiles import VehicleProfile
from .world import World

DEFAULT_DT = 0.1


@dataclass
class LaneCheck:
    lane_id: str | None
    offset_m: float
    lane_width: float
    edge_overshoot_m: float
    inside_bounds: bool


class LocalSimulator:
    def __init__(
        self,
        scenario: dict,
        map_data: MapData,
        ego_profile: VehicleProfile,
        dt: float = DEFAULT_DT,
    ):
        self.scenario = scenario
        self.map_data = map_data
        self.ego_profile = ego_profile
        self.dt = validate_timestep(dt)
        self.last_dt = self.dt
        self.world = World.create(scenario, map_data, ego_profile)
        self.prev_route_s = self.world.ego.route_s
        self.distance_m = 0.0
        self.last_route_s = self.world.ego.route_s

    def reset(self) -> None:
        """Restore the simulator to its initial state while keeping the timestep."""
        self.world = World.create(self.scenario, self.map_data, self.ego_profile)
        self.prev_route_s = self.world.ego.route_s
        self.distance_m = 0.0
        self.last_route_s = self.world.ego.route_s
        self.last_dt = self.dt

    @property
    def route(self) -> Route:
        return self.world.route

    @property
    def sim_time(self) -> float:
        return self.world.sim_time

    @property
    def tick(self) -> int:
        return self.world.tick

    def step(self, command: ControlCommand, dt: float | None = None) -> dict:
        dt = validate_timestep(self.dt if dt is None else dt)
        self.last_dt = dt
        world = self.world
        ego = world.ego
        world.apply_scripted_events()
        world.update_actors(dt)
        new_state = step_vehicle(
            ego.state, ego.profile, command, dt, friction=float(world.weather.get("friction", 1.0))
        )
        travelled = max(new_state.speed, ego.state.speed) * dt
        ego.state = new_state
        ego.distance_travelled += travelled
        self.distance_m += travelled

        projection = self.route.project((new_state.x, new_state.y))
        route_s = max(self.last_route_s, min(projection["s"], self.route.length))
        self.last_route_s = route_s
        segment = self.route.segment_at(route_s)
        ego.route_s = route_s
        ego.lane_id = segment.lane_id
        ego.lane_s = self.route.lane_local_s(route_s)

        world.sim_time = round(world.sim_time + dt, 6)
        world.tick += 1
        world._refresh_sensor_health()

        return {
            "ego": self.ego_snapshot(),
            "collisions": self.detect_collisions(),
            "lane_check": self.lane_check().__dict__,
            "signals": world.signals(),
            "sensor_health": world.sensor_health_snapshot(),
        }

    def ego_snapshot(self) -> dict:
        ego = self.world.ego
        state = ego.state
        segment = self.route.segment_at(ego.route_s)
        return {
            "x": round(state.x, 3),
            "y": round(state.y, 3),
            "heading": round(state.heading, 4),
            "speed_mps": round(state.speed, 3),
            "speed_kmh": round(state.speed * 3.6, 1),
            "accel_mps2": round(state.accel, 3),
            "steer_rad": round(state.steer, 4),
            "length": ego.profile.length,
            "width": ego.profile.width,
            "profile_id": ego.profile.id,
            "lane_id": ego.lane_id,
            "lane_s": round(ego.lane_s, 2),
            "lane_length": round(segment.length, 2),
            "route_s": round(ego.route_s, 2),
            "route_length": round(self.route.length, 2),
            "route_completion_pct": round(
                min(100.0, ego.route_s / max(self.route.length, 1e-6) * 100), 2
            ),
            "lane_speed_limit_kmh": round(segment.speed_limit_mps * 3.6, 1),
            "distance_m": round(ego.distance_travelled, 2),
        }

    def collision_pairs(self) -> list[tuple[str, float]]:
        ego = self.world.ego
        state = ego.state
        pairs = []
        for actor in self.world.actors.values():
            if not actor.alive:
                continue
            if obb_overlap(
                (state.x, state.y),
                state.heading,
                ego.profile.length,
                ego.profile.width,
                (actor.x, actor.y),
                actor.heading,
                actor.length,
                actor.width,
            ):
                pairs.append(actor.id)
        return pairs

    def detect_collisions(self) -> list[dict]:
        details = []
        for actor_id in self.collision_pairs():
            actor = self.world.actors[actor_id]
            details.append(
                {"actor_id": actor_id, "kind": actor.kind, "profile_id": actor.profile_id}
            )
        return details

    def lane_check(self) -> LaneCheck:
        state = self.world.ego.state
        bounds = self.map_data.bounds
        inside = (
            bounds["min_x"] <= state.x <= bounds["max_x"]
            and bounds["min_y"] <= state.y <= bounds["max_y"]
        )
        segment = self.route.segment_at(self.world.ego.route_s)
        lane = self.map_data.lanes[segment.lane_id]
        projection = project_point_to_polyline((state.x, state.y), lane.points)
        offset = projection["distance"]
        overshoot = offset + self.ego_profile.width / 2.0 - lane.width / 2.0
        return LaneCheck(lane.id, round(offset, 3), lane.width, round(overshoot, 3), inside)

    def snapshot(self) -> dict:
        world = self.world
        return {
            "sim_time": round(world.sim_time, 2),
            "tick": world.tick,
            "scenario_id": self.scenario["scenario_id"],
            "map_id": self.map_data.id,
            "seed": world.seed,
            "weather": dict(world.weather),
            "bounds": dict(self.map_data.bounds),
            "ego": self.ego_snapshot(),
            "actors": [a.to_dict() for a in world.actors.values() if a.alive],
            "signals": world.signals(),
            "sensor_health": world.sensor_health_snapshot(),
            "event_log": list(world.event_log),
            "collisions": self.detect_collisions(),
            "lane_check": self.lane_check().__dict__,
            "map_name": self.map_data.name,
        }

    def is_finished(self) -> bool:
        ego = self.world.ego
        reached_end = ego.route_s >= self.route.length - 1.0
        timed_out = self.world.sim_time >= float(self.scenario["time_limit"])
        stopped_final = reached_end and ego.state.speed < 0.05
        return timed_out or stopped_final

    def remaining_s(self) -> float:
        return max(0.0, float(self.scenario["time_limit"]) - self.world.sim_time)


def make_state(x: float, y: float, heading: float, speed: float) -> VehicleState:
    return VehicleState(x=x, y=y, heading=heading, speed=speed)
