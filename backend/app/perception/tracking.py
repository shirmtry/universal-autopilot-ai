"""Multi-object tracker using greedy nearest-neighbour association."""

from __future__ import annotations

import math
from dataclasses import dataclass

from simulation.local_simulator.geometry import wrap_angle


@dataclass
class Track:
    track_id: str
    kind: str
    x: float
    y: float
    vx: float
    vy: float
    heading: float
    speed: float
    length: float
    width: float
    age: int = 1
    hits: int = 1
    misses: int = 0
    confidence: float = 0.8
    distance: float = 0.0

    def predicted_position(self, dt: float) -> tuple[float, float]:
        return self.x + self.vx * dt, self.y + self.vy * dt

    def to_dict(self) -> dict:
        return {
            "track_id": self.track_id,
            "kind": self.kind,
            "x": round(self.x, 2),
            "y": round(self.y, 2),
            "vx": round(self.vx, 2),
            "vy": round(self.vy, 2),
            "heading": round(self.heading, 3),
            "speed_mps": round(self.speed, 2),
            "speed_kmh": round(self.speed * 3.6, 1),
            "length": self.length,
            "width": self.width,
            "age": self.age,
            "misses": self.misses,
            "confidence": round(self.confidence, 3),
            "distance_m": round(self.distance, 2),
        }


class MultiObjectTracker:
    def __init__(self, gate_m: float = 3.0, max_misses: int = 5):
        self.gate_m = gate_m
        self.max_misses = max_misses
        self.tracks: dict[str, Track] = {}
        self._next_id = 1

    def reset(self) -> None:
        self.tracks.clear()
        self._next_id = 1

    def update(self, detections: list[dict], dt: float) -> list[Track]:
        predicted = {tid: track.predicted_position(dt) for tid, track in self.tracks.items()}
        unmatched = set(self.tracks.keys())
        assignments: dict[str, int] = {}
        for det_index, det in enumerate(detections):
            best_id, best_dist = None, self.gate_m
            for tid in unmatched:
                px, py = predicted[tid]
                d = math.hypot(det["x"] - px, det["y"] - py)
                track = self.tracks[tid]
                same_class = track.kind == det["kind"]
                gate = best_dist * (1.0 if same_class else 0.6)
                if d <= gate and d < best_dist:
                    best_id, best_dist = tid, d
            if best_id is not None:
                assignments[best_id] = det_index
                unmatched.discard(best_id)

        for tid, det_index in assignments.items():
            track = self.tracks[tid]
            det = detections[det_index]
            measured_vx = (det["x"] - track.x) / max(dt, 1e-3)
            measured_vy = (det["y"] - track.y) / max(dt, 1e-3)
            alpha = 0.5
            track.vx = alpha * measured_vx + (1 - alpha) * track.vx
            track.vy = alpha * measured_vy + (1 - alpha) * track.vy
            track.x, track.y = det["x"], det["y"]
            track.heading = wrap_angle(det.get("heading", track.heading))
            track.speed = math.hypot(track.vx, track.vy)
            track.length = det.get("length", track.length)
            track.width = det.get("width", track.width)
            track.distance = det.get("distance", track.distance)
            track.hits += 1
            track.age += 1
            track.misses = 0
            track.confidence = min(0.99, 0.5 + 0.05 * track.hits)

        for tid in unmatched:
            track = self.tracks[tid]
            track.misses += 1
            track.age += 1
            track.x += track.vx * dt
            track.y += track.vy * dt
            track.confidence = max(0.05, track.confidence * 0.7)
            if track.misses > self.max_misses:
                del self.tracks[tid]

        for det_index, det in enumerate(detections):
            if det_index in assignments.values():
                continue
            tid = f"trk_{self._next_id}"
            self._next_id += 1
            speed = det.get("speed", 0.0)
            heading = det.get("heading", 0.0)
            self.tracks[tid] = Track(
                track_id=tid,
                kind=det["kind"],
                x=det["x"],
                y=det["y"],
                vx=speed * math.cos(heading),
                vy=speed * math.sin(heading),
                heading=heading,
                speed=speed,
                length=det.get("length", 1.0),
                width=det.get("width", 1.0),
                distance=det.get("distance", 0.0),
                confidence=0.6 if det.get("noisy") else 0.85,
            )
        return sorted(self.tracks.values(), key=lambda t: t.distance)
