"""Independent safety monitor.

The monitor consumes raw simulator state (poses, lane geometry, signal phases,
sensor health) and the simulator's own collision/geometry checks. It never
trusts planner or perception self-reported status, and it can override the AI
with an emergency simulation stop.
"""

from __future__ import annotations

import math

from simulation.local_simulator.maps import MapData
from simulation.local_simulator.profiles import VehicleProfile


class SafetyMonitor:
    RULES = (
        "collision",
        "lane_boundary_violation",
        "unsafe_spacing",
        "red_light_violation",
        "road_departure",
        "invalid_simulation_state",
        "sensor_failure",
        "missing_telemetry",
        "simulation_timeout",
        "emergency_stop",
        "signal_crossed",
        "yellow_light_crossing",
        "imminent_collision",
    )

    def __init__(
        self,
        *,
        map_data: MapData,
        profile: VehicleProfile,
        scenario: dict,
        lane_tolerance_m: float = 0.3,
    ):
        self.map_data = map_data
        self.profile = profile
        self.scenario = scenario
        self.lane_tolerance_m = lane_tolerance_m
        self.time_limit = float(scenario["time_limit"])
        self.reset()

    def reset(self) -> None:
        self.prev_lane_id: str | None = None
        self.last_emit: dict[str, float] = {}
        self.latched_reason: str | None = None
        self.emergency_active = False
        self.timeout_reported = False
        self.events: list[dict] = []

    def _allowed(self, key: str, now: float, cooldown: float) -> bool:
        last = self.last_emit.get(key, -1e9)
        if now - last >= cooldown:
            self.last_emit[key] = now
            return True
        return False

    def _event(
        self,
        now: float,
        rule: str,
        severity: str,
        message: str,
        data: dict | None = None,
        emergency: bool = False,
    ) -> dict:
        event = {
            "t": round(now, 2),
            "rule": rule,
            "severity": severity,
            "message": message,
            "data": data or {},
            "emergency": emergency,
        }
        self.events.append(event)
        return event

    def evaluate(
        self, *, snapshot: dict, collisions: list[dict], lane_check: dict, telemetry_gap_s: float
    ) -> dict:
        now = float(snapshot["sim_time"])
        ego = snapshot["ego"]
        speed = float(ego["speed_mps"])
        lane_id = ego.get("lane_id")
        new_events: list[dict] = []
        emergency_reasons: list[str] = []
        latched = self.latched_reason is not None
        transient_emergency = False

        # ---------------------------------------------------------- collisions
        for collision in collisions:
            actor_id = collision["actor_id"]
            if self._allowed(f"collision:{actor_id}", now, 2.0):
                new_events.append(
                    self._event(
                        now,
                        "collision",
                        "critical",
                        f"Ego collided with simulated actor '{actor_id}'.",
                        {"actor_id": actor_id, "kind": collision["kind"]},
                        emergency=True,
                    )
                )
                self.latched_reason = self.latched_reason or f"collision:{actor_id}"
                latched = True

        # ------------------------------------------------ imminent collision (raw)
        # Independent forward-path check from raw poses. It does not trust the
        # planner, and requests an emergency stop when the remaining gap cannot
        # be closed with comfortable service braking.
        if speed > 4.0:
            cos_h, sin_h = math.cos(ego["heading"]), math.sin(ego["heading"])
            for actor in snapshot.get("actors", []):
                dx, dy = actor["x"] - ego["x"], actor["y"] - ego["y"]
                forward = dx * cos_h + dy * sin_h
                lateral = -dx * sin_h + dy * cos_h
                if forward <= 0.5:
                    continue
                if abs(lateral) > (self.profile.width + actor["width"]) / 2 + 0.4:
                    continue
                gap = forward - self.profile.length / 2 - max(actor["length"], 0.5) / 2
                closing = speed - float(actor["speed_mps"])
                if gap <= 0.1 or closing <= 0.5:
                    continue
                ttc = gap / closing
                required_decel = closing * closing / (2 * gap)
                if ttc <= 1.4 and required_decel >= 0.6 * self.profile.max_decel_mps2:
                    if self._allowed(f"imminent:{actor['id']}", now, 1.0):
                        new_events.append(
                            self._event(
                                now,
                                "imminent_collision",
                                "critical",
                                "Closing speed exceeds comfortable braking for the simulated gap.",
                                {
                                    "actor_id": actor["id"],
                                    "gap_m": round(gap, 2),
                                    "closing_mps": round(closing, 2),
                                    "ttc_s": round(ttc, 2),
                                    "required_decel_mps2": round(required_decel, 2),
                                },
                                emergency=True,
                            )
                        )
                    transient_emergency = True
                    emergency_reasons.append(f"imminent_collision:{actor['id']}")
                    break

        # ------------------------------------------------------ lane boundary
        if speed > 0.5 and lane_check.get("edge_overshoot_m", 0.0) > self.lane_tolerance_m:
            if self._allowed("lane", now, 1.0):
                new_events.append(
                    self._event(
                        now,
                        "lane_boundary_violation",
                        "major",
                        "Ego crossed a simulated lane boundary.",
                        {
                            "offset_m": lane_check["offset_m"],
                            "edge_overshoot_m": lane_check["edge_overshoot_m"],
                            "lane_id": lane_check["lane_id"],
                        },
                    )
                )

        # ------------------------------------------------------ road departure
        if not lane_check.get("inside_bounds", True) or lane_check.get("offset_m", 0.0) > 8.0:
            if self._allowed("road_departure", now, 2.0):
                new_events.append(
                    self._event(
                        now,
                        "road_departure",
                        "critical",
                        "Ego left the simulated road boundary.",
                        dict(lane_check),
                        emergency=True,
                    )
                )
                self.latched_reason = self.latched_reason or "road_departure"
                latched = True

        # ------------------------------------------------------ invalid state
        values = (ego["x"], ego["y"], ego["heading"], speed)
        invalid = any(not math.isfinite(v) for v in values) or speed < -0.001
        invalid = invalid or speed > self.profile.max_speed_mps + 1.0
        if invalid:
            if self._allowed("invalid_state", now, 2.0):
                new_events.append(
                    self._event(
                        now,
                        "invalid_simulation_state",
                        "critical",
                        "Simulator reported an invalid ego state.",
                        {"ego": ego},
                        emergency=True,
                    )
                )
                self.latched_reason = self.latched_reason or "invalid_simulation_state"
                latched = True

        # ------------------------------------------------------ unsafe spacing
        threshold = max(1.5, 0.5 * speed)
        for actor in snapshot.get("actors", []):
            if actor.get("kind") != "vehicle" or actor.get("lane_id") != lane_id:
                continue
            gap = actor["lane_s"] - ego["lane_s"] - (self.profile.length + actor["length"]) / 2
            if 0.0 <= gap < threshold and actor["speed_mps"] < speed:
                if self._allowed(f"spacing:{actor['id']}", now, 2.0):
                    new_events.append(
                        self._event(
                            now,
                            "unsafe_spacing",
                            "warning",
                            "Unsafe simulated spacing to the vehicle ahead.",
                            {
                                "actor_id": actor["id"],
                                "gap_m": round(gap, 2),
                                "threshold_m": round(threshold, 2),
                            },
                        )
                    )

        # ---------------------------------------------------- signal crossing
        if self.prev_lane_id is not None and lane_id != self.prev_lane_id:
            light = self.map_data.light_for_lane(self.prev_lane_id)
            if light is not None:
                state, _ = light.state_at(now)
                new_events.append(
                    self._event(
                        now,
                        "signal_crossed",
                        "info",
                        f"Ego crossed a signalised stop line on {state}.",
                        {
                            "light_id": light.id,
                            "state": state,
                            "lane_from": self.prev_lane_id,
                            "lane_to": lane_id,
                        },
                    )
                )
                if state == "red":
                    new_events.append(
                        self._event(
                            now,
                            "red_light_violation",
                            "critical",
                            "Ego crossed a stop line during a red phase.",
                            {"light_id": light.id},
                            emergency=True,
                        )
                    )
                    self.latched_reason = self.latched_reason or f"red_light:{light.id}"
                    latched = True
                elif state == "yellow":
                    new_events.append(
                        self._event(
                            now,
                            "yellow_light_crossing",
                            "warning",
                            "Ego crossed a stop line during a yellow phase.",
                            {"light_id": light.id},
                        )
                    )

        # ------------------------------------------------------- sensor health
        health = snapshot.get("sensor_health", {})
        for sensor in ("camera", "lidar"):
            info = health.get(sensor, {})
            if info.get("enabled", True) and not info.get("healthy", True):
                if self._allowed(f"sensor_failure:{sensor}", now, 2.0):
                    new_events.append(
                        self._event(
                            now,
                            "sensor_failure",
                            "warning",
                            f"Simulated {sensor} sensor is unhealthy.",
                            {"sensor": sensor, "failure": info.get("failure")},
                        )
                    )
                if sensor == "camera":
                    transient_emergency = True
                    emergency_reasons.append("camera_unavailable")

        # ------------------------------------------------- missing telemetry
        if telemetry_gap_s > 1.0:
            if self._allowed("telemetry", now, 2.0):
                new_events.append(
                    self._event(
                        now,
                        "missing_telemetry",
                        "critical",
                        "Telemetry gap exceeded the safety threshold.",
                        {"gap_s": round(telemetry_gap_s, 2)},
                        emergency=True,
                    )
                )
                self.latched_reason = self.latched_reason or "missing_telemetry"
                latched = True

        # ---------------------------------------------------------- timeout
        timed_out = now >= self.time_limit
        if timed_out and not self.timeout_reported:
            self.timeout_reported = True
            new_events.append(
                self._event(
                    now,
                    "simulation_timeout",
                    "major",
                    "Scenario time limit reached.",
                    {"time_limit_s": self.time_limit},
                )
            )

        emergency_now = latched or transient_emergency
        new_emergency = emergency_now and not self.emergency_active
        if new_emergency:
            reasons = [self.latched_reason] if self.latched_reason else []
            reasons.extend(emergency_reasons)
            new_events.append(
                self._event(
                    now,
                    "emergency_stop",
                    "critical",
                    "Independent safety monitor requested an emergency simulation stop.",
                    {"reasons": [r for r in reasons if r]},
                    emergency=True,
                )
            )
        self.emergency_active = emergency_now
        self.prev_lane_id = lane_id
        return {
            "events": new_events,
            "emergency_requested": emergency_now,
            "new_emergency": new_emergency,
            "latched_reason": self.latched_reason,
            "timeout": timed_out,
            "sensor_emergency": transient_emergency,
            "counts": {
                "collisions": sum(1 for e in self.events if e["rule"] == "collision"),
                "lane_violations": sum(
                    1 for e in self.events if e["rule"] == "lane_boundary_violation"
                ),
                "red_light_violations": sum(
                    1 for e in self.events if e["rule"] == "red_light_violation"
                ),
                "emergency_stops": sum(1 for e in self.events if e["rule"] == "emergency_stop"),
            },
        }
