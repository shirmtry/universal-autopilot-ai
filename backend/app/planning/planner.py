"""Deterministic rule-based lane planner for the local simulator."""

from __future__ import annotations

import math

from simulation.local_simulator.dynamics import braking_distance
from simulation.local_simulator.geometry import clamp, project_point_to_polyline, wrap_angle
from simulation.local_simulator.maps import MapData, Route


class LanePlanner:
    def __init__(self):
        self.stop_margin_m = 3.0
        self.obstacle_lookahead_m = 65.0
        self.light_lookahead_m = 60.0
        self.follow_gap_base_m = 2.5
        self.follow_time_s = 1.2

    def _curve_speed_cap(self, route: Route, route_s: float, profile) -> float:
        """Lateral-acceleration cap from the route heading change over short previews."""
        cap = float("inf")
        for offset in (0.0, 6.0, 12.0):
            start = min(route_s + offset, max(route.length - 1.0, 0.0))
            end = min(start + 8.0, route.length)
            if end - start < 2.0:
                continue
            heading_a = route.point_at(start)[1]
            heading_b = route.point_at(end)[1]
            curvature = abs(wrap_angle(heading_b - heading_a)) / (end - start)
            if curvature > 1e-4:
                cap = min(cap, math.sqrt(profile.max_lateral_accel_mps2 * 0.85 / curvature))
        return cap

    def plan(
        self,
        *,
        snapshot: dict,
        route: Route,
        map_data: MapData,
        tracks: list[dict],
        prediction: dict,
        exposure: dict,
        emergency: bool,
        sensor_degraded: bool,
    ) -> dict:
        ego = snapshot["ego"]
        profile = exposure["profile"]
        route_s = float(ego["route_s"])
        speed = float(ego["speed_mps"])
        segment = route.segment_at(route_s)
        speed_limit = segment.speed_limit_mps
        for offset in (15.0, 30.0):
            next_seg = route.segment_at(min(route_s + offset, route.length))
            speed_limit = min(speed_limit, next_seg.speed_limit_mps)
        visibility = float(snapshot["weather"]["visibility"])
        weather_cap = (15.0 + 65.0 * visibility) / 3.6
        target = min(speed_limit, weather_cap)
        hazards: list[dict] = []
        reasons: list[str] = []

        curve_cap = self._curve_speed_cap(route, route_s, profile)
        if curve_cap < target:
            target = curve_cap
            hazards.append({"type": "curve_speed_limit", "cap_kmh": round(curve_cap * 3.6, 1)})
            reasons.append("curve")

        if emergency:
            target = 0.0
            reasons.append("safety_emergency_stop")

        if sensor_degraded:
            target = 0.0
            hazards.append({"type": "sensor_degraded", "detail": "required sensor unhealthy"})
            reasons.append("sensor_degraded_stop")

        # ------------------------------------------------------------- objects
        for track in sorted(tracks, key=lambda t: t["distance_m"]):
            projection = project_point_to_polyline((track["x"], track["y"]), route.points)
            lateral = projection["distance"]
            ahead = projection["s"] - route_s
            if lateral > 2.4 or ahead < 0.0 or ahead > self.obstacle_lookahead_m:
                continue
            if track["kind"] in ("pedestrian", "obstacle"):
                clearance = ahead - (
                    profile.length / 2 + max(track["length"], 0.5) / 2 + self.stop_margin_m
                )
                allowed = math.sqrt(2 * profile.max_decel_mps2 * max(clearance, 0.0)) * 0.8
                if clearance < 4.0:
                    allowed = 0.0
                if allowed < target:
                    target = allowed
                    hazards.append(
                        {
                            "type": "stop_for_object",
                            "kind": track["kind"],
                            "distance_m": round(ahead, 1),
                            "clearance_m": round(clearance, 1),
                        }
                    )
                    reasons.append("obstacle_ahead")
            else:
                gap = ahead - (profile.length / 2 + track["length"] / 2)
                safe_gap = self.follow_gap_base_m + self.follow_time_s * speed
                if gap < safe_gap:
                    follow_speed = max(0.0, track["speed_mps"] - 1.0)
                    if gap < 4.0:
                        follow_speed = 0.0
                    if follow_speed < target:
                        target = follow_speed
                        hazards.append(
                            {
                                "type": "follow_lead_vehicle",
                                "track_id": track["track_id"],
                                "gap_m": round(gap, 1),
                                "lead_speed_kmh": round(track["speed_mps"] * 3.6, 1),
                            }
                        )
                        reasons.append("follow_lead_vehicle")

        # --------------------------------------------------------- traffic light
        light = map_data.light_for_lane(segment.lane_id)
        signal_state = None
        if light is not None and segment.lane_id in light.lanes:
            state, remaining = light.state_at(snapshot["sim_time"])
            signal_state = {
                "light_id": light.id,
                "state": state,
                "remaining_s": round(remaining, 1),
                "distance_to_stop_line_m": round(segment.end_s - route_s, 1),
            }
            stop_s = segment.end_s - light.stop_line_offset_m - 0.5
            clearance = stop_s - (route_s + profile.length / 2)
            should_stop = state == "red"
            if state == "yellow":
                can_stop = clearance > braking_distance(speed, profile.max_decel_mps2) + 1.0
                should_stop = can_stop
                if not can_stop:
                    hazards.append(
                        {
                            "type": "yellow_light_clearance",
                            "distance_m": round(max(clearance, 0), 1),
                        }
                    )
            if (
                should_stop
                and clearance > -0.5
                and segment.end_s - route_s < self.light_lookahead_m
            ):
                allowed = math.sqrt(2 * profile.max_decel_mps2 * max(clearance, 0.0)) * 0.85
                if clearance < 3.0:
                    allowed = 0.0
                if allowed < target:
                    target = allowed
                    hazards.append(
                        {
                            "type": "traffic_light_stop",
                            "state": state,
                            "light_id": light.id,
                            "clearance_m": round(max(clearance, 0), 1),
                        }
                    )
                    reasons.append("traffic_light_stop")

        # --------------------------------------------------------- route finish
        remaining = route.length - route_s
        if remaining < 30.0:
            # Creep to the final metre so the run ends at the route end rather than
            # stalling a couple of metres short and waiting for the stationary timeout.
            finish_speed = clamp((remaining - 0.25) * 0.7, 0.0, 3.0)
            if finish_speed < target:
                target = finish_speed
                hazards.append({"type": "route_end", "remaining_m": round(remaining, 1)})
                reasons.append("route_end")

        if prediction.get("unsafe"):
            closest = prediction["conflicts"][0] if prediction.get("conflicts") else None
            if closest and closest.get("ttc_s") is not None and closest["ttc_s"] <= 2.0:
                target = min(target, max(0.0, speed * 0.5))
                hazards.append(
                    {
                        "type": "predicted_conflict",
                        "track_id": closest["track_id"],
                        "ttc_s": closest["ttc_s"],
                        "risk": closest["risk"],
                    }
                )
                reasons.append("predicted_conflict")

        target = clamp(target, 0.0, profile.max_speed_mps)
        lookahead = clamp(2.5 + 0.4 * speed, 4.0, 20.0)
        if target < 0.3 and speed < 0.5:
            lookahead = 4.0
        target_s = min(route_s + lookahead, max(route.length - 0.5, 0.0))
        target_point, target_heading = route.point_at(target_s)
        reason = reasons[-1] if reasons else "follow_route"
        return {
            "target_speed_mps": round(target, 3),
            "target_speed_kmh": round(target * 3.6, 1),
            "target_point": [round(target_point[0], 2), round(target_point[1], 2)],
            "target_heading": round(target_heading, 4),
            "lookahead_m": round(lookahead, 1),
            "lane_id": segment.lane_id,
            "lane_speed_limit_kmh": round(segment.speed_limit_mps * 3.6, 1),
            "weather_speed_cap_kmh": round(weather_cap * 3.6, 1),
            "reason": reason,
            "hazards": hazards,
            "signal": signal_state,
            "degraded": sensor_degraded,
            "emergency": emergency,
            "route_completion_pct": round(min(100.0, route_s / max(route.length, 1e-6) * 100), 2),
        }
