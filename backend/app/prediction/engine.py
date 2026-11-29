"""Constant-velocity trajectory prediction with uncertainty and conflict scoring."""

from __future__ import annotations

import math

from simulation.local_simulator.geometry import clamp, project_point_to_polyline
from simulation.local_simulator.maps import Route


class TrajectoryPredictor:
    def __init__(
        self, horizon_s: float = 2.0, step_s: float = 0.5, conflict_distance_m: float = 2.5
    ):
        self.horizon_s = horizon_s
        self.step_s = step_s
        self.conflict_distance_m = conflict_distance_m

    def predict(self, tracks: list[dict], ego: dict, route: Route, weather: dict) -> dict:
        visibility = float(weather.get("visibility", 1.0))
        ego_speed = float(ego["speed_mps"])
        ego_route_s = float(ego["route_s"])
        times = []
        t = self.step_s
        while t <= self.horizon_s + 1e-9:
            times.append(round(t, 2))
            t += self.step_s
        ego_future = []
        for time_s in times:
            s = min(ego_route_s + ego_speed * time_s, route.length)
            point, _ = route.point_at(s)
            ego_future.append({"t": time_s, "x": round(point[0], 2), "y": round(point[1], 2)})

        predictions = []
        conflicts = []
        max_risk = 0.0
        for track in tracks:
            points = []
            for time_s in times:
                x = track["x"] + track["vx"] * time_s
                y = track["y"] + track["vy"] * time_s
                base = 0.12 if track["kind"] == "obstacle" else 0.2
                uncertainty = base + 0.35 * time_s + (1.0 - visibility) * 1.2 * time_s
                points.append(
                    {
                        "t": time_s,
                        "x": round(x, 2),
                        "y": round(y, 2),
                        "uncertainty_m": round(uncertainty, 2),
                    }
                )
            confidence = round(1.0 / (1.0 + 0.15 * self.horizon_s + (1 - visibility)), 3)
            predictions.append(
                {
                    "track_id": track["track_id"],
                    "kind": track["kind"],
                    "method": "constant_velocity",
                    "confidence": confidence,
                    "points": points,
                }
            )

            projection = project_point_to_polyline((track["x"], track["y"]), route.points)
            lateral = projection["distance"]
            ahead = projection["s"] - ego_route_s
            if lateral > 4.0 or ahead < -1.0 or ahead > 60.0:
                continue
            min_dist = float("inf")
            ttc = None
            for step, ego_point in zip(times, ego_future):
                track_point = next(p for p in points if p["t"] == step)
                d = math.hypot(track_point["x"] - ego_point["x"], track_point["y"] - ego_point["y"])
                if d < min_dist:
                    min_dist = d
                    ttc = step
            risk = clamp(1.0 - min_dist / 4.0, 0.0, 1.0)
            max_risk = max(max_risk, risk)
            if min_dist < self.conflict_distance_m:
                conflicts.append(
                    {
                        "track_id": track["track_id"],
                        "kind": track["kind"],
                        "min_distance_m": round(min_dist, 2),
                        "ttc_s": ttc,
                        "risk": round(risk, 3),
                        "confidence": confidence,
                    }
                )
        conflicts.sort(key=lambda c: c["min_distance_m"])
        return {
            "horizon_s": self.horizon_s,
            "step_s": self.step_s,
            "method": "constant_velocity",
            "ego_future": ego_future,
            "predictions": predictions,
            "conflicts": conflicts,
            "max_risk": round(max_risk, 3),
            "unsafe": any(c["risk"] >= 0.6 for c in conflicts),
            "uncertainty_note": "uncertainty grows with horizon and reduced visibility",
        }
