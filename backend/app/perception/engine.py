"""Perception engine: simulation ground-truth and clearly labelled demo modes."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

from backend.app.perception.tracking import MultiObjectTracker
from simulation.local_simulator.dynamics import validate_timestep

DETECTION_KINDS = {"vehicle": "vehicle", "pedestrian": "pedestrian", "obstacle": "obstacle"}
DEFAULT_DT = 0.1


@dataclass
class PerceptionConfig:
    mode: str = "ground_truth"
    camera_enabled: bool = True
    camera_range_m: float = 90.0
    lidar_enabled: bool = True
    lidar_range_m: float = 60.0


class PerceptionEngine:
    def __init__(self, seed: int = 0):
        self.tracker = MultiObjectTracker()
        self.seed = seed

    def reset(self) -> None:
        self.tracker.reset()

    def effective_ranges(
        self, snapshot: dict, config: PerceptionConfig
    ) -> tuple[float, float, float]:
        weather = snapshot.get("weather", {})
        visibility = float(weather.get("visibility", 1.0))
        health = snapshot.get("sensor_health", {})
        cam_ok = config.camera_enabled and health.get("camera", {}).get("healthy", True)
        lidar_ok = config.lidar_enabled and health.get("lidar", {}).get("healthy", True)
        cam_range = config.camera_range_m * (0.15 + 0.85 * visibility) if cam_ok else 0.0
        lidar_range = config.lidar_range_m * (0.35 + 0.65 * visibility) if lidar_ok else 0.0
        return cam_range, lidar_range, max(cam_range, lidar_range)

    def process(
        self,
        snapshot: dict,
        config: PerceptionConfig,
        map_signs: tuple[dict, ...],
        dt: float = DEFAULT_DT,
    ) -> dict:
        dt = validate_timestep(dt)
        ego = snapshot["ego"]
        ex, ey = ego["x"], ego["y"]
        cam_range, lidar_range, effective = self.effective_ranges(snapshot, config)
        mode = config.mode
        rng = random.Random(self.seed * 100003 + snapshot["tick"] * 7919)
        visibility = float(snapshot.get("weather", {}).get("visibility", 1.0))
        detections: list[dict] = []

        unavailable = effective <= 0.5
        if not unavailable:
            for actor in snapshot.get("actors", []):
                distance = math.hypot(actor["x"] - ex, actor["y"] - ey)
                if distance > effective:
                    continue
                if mode == "demo_perception":
                    miss_p = min(0.9, max(0.0, 0.05 + 0.55 * (1 - visibility) + 0.004 * distance))
                    if rng.random() < miss_p:
                        continue
                    sigma = 0.15 + 0.6 * (1 - visibility) + 0.02 * distance
                    x = actor["x"] + rng.gauss(0, sigma)
                    y = actor["y"] + rng.gauss(0, sigma)
                    heading = actor["heading"] + rng.gauss(0, 0.03)
                    speed = max(0.0, actor["speed_mps"] + rng.gauss(0, 0.3))
                else:
                    x, y = actor["x"], actor["y"]
                    heading = actor["heading"]
                    speed = actor["speed_mps"]
                detections.append(
                    {
                        "kind": DETECTION_KINDS.get(actor["kind"], actor["kind"]),
                        "x": x,
                        "y": y,
                        "heading": heading,
                        "speed": speed,
                        "length": actor["length"],
                        "width": actor["width"],
                        "distance": math.hypot(x - ex, y - ey),
                        "noisy": mode == "demo_perception",
                    }
                )

        tracks = self.tracker.update(detections, dt=dt)

        sign_detections = []
        if cam_range > 1.0:
            for sign in map_signs:
                distance = math.hypot(sign["position"][0] - ex, sign["position"][1] - ey)
                if distance <= cam_range:
                    sign_detections.append(
                        {
                            "sign_id": sign["id"],
                            "type": sign["type"],
                            "value": sign.get("value"),
                            "distance_m": round(distance, 1),
                            "position": sign["position"],
                            "source": "simulation_map_ground_truth",
                        }
                    )

        return {
            "mode": mode,
            "is_ground_truth": mode == "ground_truth",
            "accuracy_claim": (
                "none: simulation ground truth is not camera-based CV accuracy"
                if mode == "ground_truth"
                else "none: synthetic perturbation demonstration only"
            ),
            "sensor_health": snapshot.get("sensor_health", {}),
            "camera_range_m": round(cam_range, 1),
            "lidar_range_m": round(lidar_range, 1),
            "effective_range_m": round(effective, 1),
            "available": not unavailable,
            "degraded": unavailable
            or not snapshot.get("sensor_health", {}).get("camera", {}).get("healthy", True),
            "raw_detection_count": len(detections),
            "detections": [
                {
                    "kind": d["kind"],
                    "x": round(d["x"], 2),
                    "y": round(d["y"], 2),
                    "distance_m": round(d["distance"], 2),
                }
                for d in detections
            ],
            "tracks": [track.to_dict() for track in tracks],
            "track_count": len(tracks),
            "signs": sign_detections,
        }
