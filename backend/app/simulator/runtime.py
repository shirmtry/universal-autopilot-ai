"""Simulation runtime: deterministic closed loop used by live and headless runs."""

from __future__ import annotations

import copy
import hashlib
import json
import time
from dataclasses import dataclass

from backend.app.control.controller import VehicleController
from backend.app.evaluation.evaluator import RunEvaluator
from backend.app.models.registry import model_by_id
from backend.app.perception.engine import PerceptionConfig, PerceptionEngine
from backend.app.perception.environment import EnvironmentBuilder
from backend.app.planning.planner import LanePlanner
from backend.app.prediction.engine import TrajectoryPredictor
from backend.app.safety.monitor import SafetyMonitor
from simulation.local_simulator.dynamics import validate_timestep
from simulation.local_simulator.engine import DEFAULT_DT, LocalSimulator
from simulation.local_simulator.maps import MapData, load_map
from simulation.local_simulator.profiles import VehicleProfile, load_profile

ALLOWED_PERCEPTION_MODES = ("ground_truth", "demo_perception")


@dataclass
class Overrides:
    seed: int | None = None
    time_limit: float | None = None
    weather: dict | None = None
    perception_mode: str | None = None
    ego_speed_kmh: float | None = None
    dt: float | None = None


class SimulationRuntime:
    def __init__(
        self,
        *,
        scenario: dict,
        profile: VehicleProfile,
        map_data: MapData,
        model_id: str,
        overrides: Overrides | None = None,
    ):
        self.scenario = copy.deepcopy(scenario)
        self.profile = profile
        self.map_data = map_data
        self.model_id = model_id
        self.overrides = overrides or Overrides()
        self._apply_overrides()
        scenario_dt = self.scenario.get("simulation_configuration", {}).get("dt", DEFAULT_DT)
        resolved_dt = self.overrides.dt if self.overrides.dt is not None else scenario_dt
        self.sim = LocalSimulator(self.scenario, self.map_data, self.profile, dt=resolved_dt)
        sensor_cfg = self.scenario.get("sensor_configuration", {})
        self.perception = PerceptionEngine(seed=int(self.scenario["random_seed"]))
        self.perception_config = PerceptionConfig(
            mode=sensor_cfg.get("perception_mode", "ground_truth"),
            camera_enabled=bool(sensor_cfg.get("camera", {}).get("enabled", True)),
            camera_range_m=float(sensor_cfg.get("camera", {}).get("range_m", 90)),
            lidar_enabled=bool(sensor_cfg.get("lidar", {}).get("enabled", True)),
            lidar_range_m=float(sensor_cfg.get("lidar", {}).get("range_m", 60)),
        )
        self.environment = EnvironmentBuilder()
        self.predictor = TrajectoryPredictor()
        self.planner = LanePlanner()
        self.controller = VehicleController(profile)
        self.safety = SafetyMonitor(map_data=map_data, profile=profile, scenario=self.scenario)
        self.safety.prev_lane_id = self.sim.world.ego.lane_id
        self.evaluator = RunEvaluator(
            scenario=self.scenario,
            profile_id=profile.id,
            model_id=model_id,
            perception_mode=self.perception_config.mode,
            route_length=self.sim.route.length,
            seed=int(self.scenario["random_seed"]),
        )
        self._hash = hashlib.sha256()
        self._last_world_event = 0
        self._stationary_time_s = 0.0
        self._emergency_stop_time_s = 0.0
        self._last_plan_reason: str | None = None
        self.pending_safety_events: list[dict] = []
        self.pending_events: list[dict] = []
        self.latest_frame: dict = {}
        self.done = False
        self.done_reason: str | None = None
        self.telemetry_gap_s = self.sim.dt

    def set_ids(self, run_id: str, session_id: str | None) -> None:
        self.run_id = run_id
        self.session_id = session_id

    def _apply_overrides(self) -> None:
        scenario = self.scenario
        if self.overrides.seed is not None:
            if not 0 <= self.overrides.seed <= 2**31 - 1:
                raise ValueError("seed must be within [0, 2^31-1]")
            scenario["random_seed"] = int(self.overrides.seed)
        if self.overrides.time_limit is not None:
            if not 5.0 <= self.overrides.time_limit <= 600.0:
                raise ValueError("time_limit override must be within [5, 600] seconds")
            scenario["time_limit"] = float(self.overrides.time_limit)
        if self.overrides.weather:
            weather = dict(scenario["weather_configuration"])
            for key in ("condition", "visibility", "friction", "ambient_lux"):
                if key in self.overrides.weather and self.overrides.weather[key] is not None:
                    weather[key] = self.overrides.weather[key]
            if not 0.0 <= float(weather["visibility"]) <= 1.0:
                raise ValueError("weather.visibility must be within [0, 1]")
            if not 0.1 <= float(weather["friction"]) <= 1.0:
                raise ValueError("weather.friction must be within [0.1, 1]")
            scenario["weather_configuration"] = weather
        if self.overrides.perception_mode:
            if self.overrides.perception_mode not in ALLOWED_PERCEPTION_MODES:
                raise ValueError(f"perception_mode must be one of {ALLOWED_PERCEPTION_MODES}")
            scenario.setdefault("sensor_configuration", {})["perception_mode"] = (
                self.overrides.perception_mode
            )
        if self.overrides.ego_speed_kmh is not None:
            if not 0.0 <= self.overrides.ego_speed_kmh <= 200.0:
                raise ValueError("ego_speed_kmh override must be within [0, 200]")
            scenario["initial_conditions"]["ego_speed_kmh"] = float(self.overrides.ego_speed_kmh)
        if self.overrides.dt is not None:
            validate_timestep(self.overrides.dt)

    def _update_hash(self, snapshot: dict, safety_result: dict) -> None:
        canonical = {
            "tick": snapshot["tick"],
            "sim_time": round(snapshot["sim_time"], 3),
            "ego": [
                round(snapshot["ego"]["x"], 3),
                round(snapshot["ego"]["y"], 3),
                round(snapshot["ego"]["heading"], 4),
                round(snapshot["ego"]["speed_mps"], 3),
            ],
            "actors": sorted(
                [
                    a["id"],
                    round(a["x"], 2),
                    round(a["y"], 2),
                    round(a["heading"], 3),
                    round(a["speed_mps"], 2),
                ]
                for a in snapshot["actors"]
            ),
            "safety": [e["rule"] for e in safety_result.get("events", [])],
            "collisions": sorted(c["actor_id"] for c in snapshot.get("collisions", [])),
        }
        self._hash.update(json.dumps(canonical, sort_keys=True).encode("utf-8"))

    def tick(self, telemetry_gap_s: float | None = None) -> dict:
        if self.done:
            return self.latest_frame
        gap = self.sim.dt if telemetry_gap_s is None else telemetry_gap_s
        start = time.perf_counter()
        snapshot = self.sim.snapshot()

        perception = self.perception.process(
            snapshot, self.perception_config, self.map_data.signs, dt=self.sim.dt
        )
        environment = self.environment.build(snapshot, self.map_data, self.sim.route, perception)
        prediction = self.predictor.predict(
            perception["tracks"], snapshot["ego"], self.sim.route, snapshot["weather"]
        )
        emergency = self.safety.emergency_active
        plan = self.planner.plan(
            snapshot=snapshot,
            route=self.sim.route,
            map_data=self.map_data,
            tracks=perception["tracks"],
            prediction=prediction,
            exposure={"profile": self.profile},
            emergency=emergency,
            sensor_degraded=bool(perception["degraded"] and not perception["available"]),
        )
        control = self.controller.compute(snapshot["ego"], plan, self.sim.dt, emergency=emergency)
        self._last_plan_reason = plan.get("reason")
        latency_ms = (time.perf_counter() - start) * 1000.0

        step_result = self.sim.step(control["command"])
        post = self.sim.snapshot()
        safety_result = self.safety.evaluate(
            snapshot=post,
            collisions=step_result["collisions"],
            lane_check=step_result["lane_check"],
            telemetry_gap_s=gap,
        )
        self.evaluator.observe(
            snapshot=post,
            safety_result=safety_result,
            prediction=prediction,
            latency_ms=latency_ms,
        )
        self._update_hash(post, safety_result)
        self.pending_safety_events.extend(safety_result["events"])

        world_events = self.sim.world.event_log[self._last_world_event :]
        self._last_world_event = len(self.sim.world.event_log)
        for event in world_events:
            self.pending_events.append(
                {
                    "t": event["t"],
                    "type": event["type"],
                    "severity": "info",
                    "message": f"Scripted scenario event: {event['type']}",
                    "data": event["data"],
                }
            )

        speed = float(post["ego"]["speed_mps"])
        if speed < 0.05:
            self._stationary_time_s += self.sim.dt
        else:
            self._stationary_time_s = 0.0
        if self.safety.emergency_active and speed < 0.1:
            self._emergency_stop_time_s += self.sim.dt
        else:
            self._emergency_stop_time_s = 0.0

        frame = {
            "type": "telemetry",
            "run_id": getattr(self, "run_id", None),
            "session_id": getattr(self, "session_id", None),
            "scenario_id": self.scenario["scenario_id"],
            "map_id": self.map_data.id,
            "map_name": self.map_data.name,
            "bounds": self.map_data.bounds,
            "sim_time": round(post["sim_time"], 2),
            "dt_s": self.sim.dt,
            "tick": post["tick"],
            "seed": int(self.scenario["random_seed"]),
            "weather": post["weather"],
            "ego": post["ego"],
            "actors": post["actors"],
            "signals": post["signals"],
            "sensor_health": post["sensor_health"],
            "route_line": environment["road"]["centerline_ahead"],
            "perception": {
                "mode": perception["mode"],
                "is_ground_truth": perception["is_ground_truth"],
                "accuracy_claim": perception["accuracy_claim"],
                "available": perception["available"],
                "degraded": perception["degraded"],
                "track_count": perception["track_count"],
                "effective_range_m": perception["effective_range_m"],
                "detections": perception["detections"][:20],
                "tracks": perception["tracks"][:12],
                "signs": perception["signs"],
            },
            "prediction": {
                "method": prediction["method"],
                "horizon_s": prediction["horizon_s"],
                "conflicts": prediction["conflicts"][:5],
                "max_risk": prediction["max_risk"],
                "unsafe": prediction["unsafe"],
                "ego_future": prediction["ego_future"],
            },
            "planning": plan,
            "control": control["debug"],
            "safety": {
                "emergency_active": safety_result["emergency_requested"],
                "new_emergency": safety_result["new_emergency"],
                "latched_reason": safety_result["latched_reason"],
                "counts": safety_result["counts"],
                "events": safety_result["events"],
            },
            "collision": step_result["collisions"],
            "lane_check": step_result["lane_check"],
            "scripted_events": self.sim.world.event_log[-3:],
            "ai_latency_ms": round(latency_ms, 3),
            "environment": {
                "signals": environment["signals"],
                "object_count": environment["object_count"],
                "signs": environment["signs"],
                "timestamp_s": environment["timestamp_s"],
            },
        }
        self.latest_frame = frame

        self._check_done(post)
        return frame

    def _check_done(self, snapshot: dict) -> None:
        if self.sim.is_finished():
            self.done = True
            self.done_reason = (
                "time_limit"
                if self.sim.sim_time >= float(self.scenario["time_limit"])
                else "route_complete"
            )
        elif (
            self._stationary_time_s >= 10.0
            and self.sim.sim_time > 12.0
            and self._last_plan_reason != "traffic_light_stop"
        ):
            # A red-light queue is a legitimate long stop; other 10 s stalls end the run.
            self.done = True
            self.done_reason = "stationary_timeout"
        elif self.safety.latched_reason and self._emergency_stop_time_s >= 2.0:
            self.done = True
            self.done_reason = "emergency_stop_hold"

    def run_to_completion(self, max_steps: int = 7000) -> dict:
        steps = 0
        while not self.done and steps < max_steps:
            self.tick()
            steps += 1
        if not self.done:
            self.done = True
            self.done_reason = "step_budget_exhausted"
        return self.finalize()

    def finalize(self) -> dict:
        summary = self.evaluator.finalize()
        summary["done_reason"] = self.done_reason
        summary["telemetry_hash"] = self._hash.hexdigest()
        summary["reproducibility"]["telemetry_hash"] = self._hash.hexdigest()
        summary["scenario"] = {
            "scenario_id": self.scenario["scenario_id"],
            "scenario_name": self.scenario["scenario_name"],
            "difficulty": self.scenario["difficulty"],
            "environment": self.scenario["environment"],
            "map_id": self.scenario["map_id"],
            "time_limit_s": self.scenario["time_limit"],
            "random_seed": self.scenario["random_seed"],
            "weather": self.scenario["weather_configuration"],
        }
        summary["profile"] = {
            "id": self.profile.id,
            "name": self.profile.name,
            "category": self.profile.category,
            "simulated": True,
        }
        meta = model_by_id(self.model_id) or {}
        mode = self.perception_config.mode
        declared_validated = bool(meta.get("validated"))
        summary["model"] = {
            "id": self.model_id,
            "name": meta.get("name"),
            "kind": meta.get("kind"),
            "version": meta.get("version"),
            "status": meta.get("status", "unknown"),
            # A demo perception path is never "validated" regardless of registry intent.
            "validated": declared_validated and mode == "ground_truth",
            "declared_validated": declared_validated,
            "perception_mode": mode,
            "validation_scope": (meta.get("metrics") or {}).get(
                "validation_scope", "simulation only"
            ),
            "real_world_claims": (meta.get("metrics") or {}).get("real_world_claims", "none"),
        }
        summary["simulation_config"] = {
            "dt_s": self.sim.dt,
            "tick_hz": round(1.0 / self.sim.dt, 2),
            "weather": self.scenario["weather_configuration"],
            "sensor_configuration": self.scenario["sensor_configuration"],
            "overrides": {
                "seed": self.overrides.seed,
                "time_limit": self.overrides.time_limit,
                "ego_speed_kmh": self.overrides.ego_speed_kmh,
                "perception_mode": self.overrides.perception_mode,
                "weather": self.overrides.weather,
                "dt": self.overrides.dt,
            },
        }
        summary["safety_boundary"] = (
            "Simulation-only run. No real vehicle, CAN, OBD-II or ECU interface was used."
        )
        return summary


def runtime_from_ids(
    *,
    scenario: dict,
    profile_id: str,
    model_id: str,
    overrides: Overrides | None = None,
    profile: VehicleProfile | None = None,
) -> SimulationRuntime:
    profile = profile or load_profile(profile_id)
    map_data = load_map(scenario["map_id"])
    return SimulationRuntime(
        scenario=scenario,
        profile=profile,
        map_data=map_data,
        model_id=model_id,
        overrides=overrides,
    )
