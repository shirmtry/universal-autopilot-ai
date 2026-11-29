"""Perception, tracking and camera-LiDAR fusion (V3, simulation-only).

Perception here is an explicitly labelled *demonstration* baseline: geometric
clustering of a point cloud. No trained weights are bundled, no ground truth is
fed into the detector, and camera detections are only produced from real image
detections supplied by an external model. Fusion keeps per-object provenance and
never labels a single-sensor observation as ``fused``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from backend.app.v3.contracts import (
    CameraIntrinsics,
    Cluster3D,
    Detection2D,
    FusedObject,
    FusionStatus,
    ModelStatus,
    SensorObservation,
    SourceKind,
    Track,
)
from backend.app.v3.sensors import filter_points

BASELINE_METHOD = "euclidean_grid_clustering_v1"


# ------------------------------------------------------------------- clustering
def cluster_points(
    points: list[tuple[float, float, float, float]],
    *,
    cell_size: float = 1.5,
    min_points: int = 3,
) -> list[dict]:
    """Greedy connected-cell clustering over the XY plane (deterministic)."""
    if cell_size <= 0:
        raise ValueError("cell_size must be positive")
    cells: dict[tuple[int, int], list[int]] = {}
    for index, (x, y, _z, _intensity) in enumerate(points):
        key = (math.floor(x / cell_size), math.floor(y / cell_size))
        cells.setdefault(key, []).append(index)
    visited: set[tuple[int, int]] = set()
    clusters: list[dict] = []
    for key in sorted(cells):
        if key in visited:
            continue
        stack = [key]
        visited.add(key)
        members: list[int] = []
        while stack:
            current = stack.pop()
            members.extend(cells[current])
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    neighbour = (current[0] + dx, current[1] + dy)
                    if neighbour in cells and neighbour not in visited:
                        visited.add(neighbour)
                        stack.append(neighbour)
        if len(members) < min_points:
            continue
        xs = [points[i][0] for i in members]
        ys = [points[i][1] for i in members]
        zs = [points[i][2] for i in members]
        clusters.append(
            {
                "indices": sorted(members),
                "centroid": (sum(xs) / len(xs), sum(ys) / len(ys), sum(zs) / len(zs)),
                "extent": (max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs)),
                "count": len(members),
            }
        )
    clusters.sort(key=lambda c: (-c["count"], c["centroid"][0], c["centroid"][1]))
    return clusters


def label_cluster(extent: tuple[float, float, float], count: int) -> tuple[str, float]:
    dx, dy, dz = extent
    horizontal = max(dx, dy)
    if 3.0 <= horizontal <= 13.0 and dz <= 3.5:
        label, base = "vehicle", 0.6
    elif horizontal < 1.2 and dz < 2.2:
        label, base = "pedestrian", 0.45
    else:
        label, base = "unknown", 0.3
    confidence = min(0.95, base + min(0.3, count / 500.0))
    return label, confidence


class LidarPerception:
    """Demonstration LiDAR detector: ground filter + clustering + heuristic labels."""

    model_status = ModelStatus.DEMONSTRATION
    method = BASELINE_METHOD

    def __init__(self, *, cell_size: float = 1.5, min_points: int = 3, max_range_m: float = 80.0):
        self.cell_size = cell_size
        self.min_points = min_points
        self.max_range_m = max_range_m

    def describe(self) -> dict:
        return {
            "sensor": "lidar",
            "model_status": self.model_status.value,
            "method": self.method,
            "trained": False,
            "uses_ground_truth": False,
            "trained_weights": "none",
            "note": (
                "Geometric baseline for pipeline validation. Not a trained detector; "
                "accuracy against real scenes is not claimed."
            ),
        }

    def detect(
        self,
        observation: SensorObservation,
        points: list[tuple[float, float, float, float]],
        *,
        source: SourceKind = SourceKind.FIXTURE,
        ground_z: float | None = None,
    ) -> list[Cluster3D]:
        filtered = filter_points(points, max_range_m=self.max_range_m, ground_z=ground_z)
        clusters = cluster_points(filtered, cell_size=self.cell_size, min_points=self.min_points)
        detections: list[Cluster3D] = []
        for index, cluster in enumerate(clusters):
            label, confidence = label_cluster(cluster["extent"], cluster["count"])
            cx, cy, cz = cluster["centroid"]
            detections.append(
                Cluster3D(
                    cluster_id=f"clu_{observation.frame_id}_{index}",
                    label=label,
                    x=cx,
                    y=cy,
                    z=cz,
                    extent=cluster["extent"],
                    point_count=cluster["count"],
                    confidence=confidence,
                    sensor_id=observation.sensor_id,
                    frame_id=observation.frame_id,
                    source=source,
                )
            )
        return detections


class CameraPerception:
    """Camera detector interface.

    V3 ships **no trained camera model**. The status is ``NOT_INSTALLED`` and
    ``detect`` always returns nothing; ground truth is never substituted.
    """

    model_status = ModelStatus.NOT_INSTALLED
    method = "none"

    def describe(self) -> dict:
        return {
            "sensor": "camera",
            "model_status": self.model_status.value,
            "method": self.method,
            "trained": False,
            "uses_ground_truth": False,
            "trained_weights": "none",
            "note": "No trained camera detector is bundled. Provide real image detections externally.",
        }

    def detect(self, *_args, **_kwargs) -> list[Detection2D]:
        return []


# --------------------------------------------------------------------- tracking
class ObjectTracker:
    def __init__(
        self, *, gate_distance_m: float = 3.0, max_misses: int = 3, velocity_alpha: float = 0.4
    ):
        self.gate_distance_m = gate_distance_m
        self.max_misses = max_misses
        self.velocity_alpha = velocity_alpha
        self._tracks: list[Track] = []
        self._next_id = 0

    def reset(self) -> None:
        self._tracks = []
        self._next_id = 0

    def update(self, detections: list[Cluster3D], dt: float) -> list[Track]:
        dt = max(dt, 1e-3)
        predicted = [(t.x + t.vx * dt, t.y + t.vy * dt) for t in self._tracks]
        pairs: list[tuple[float, int, int]] = []
        for ti, _track in enumerate(self._tracks):
            px, py = predicted[ti]
            for di, detection in enumerate(detections):
                distance = math.hypot(px - detection.x, py - detection.y)
                if distance <= self.gate_distance_m:
                    pairs.append((distance, ti, di))
        pairs.sort()
        used_tracks: set[int] = set()
        used_detections: set[int] = set()
        assigned: dict[int, int] = {}
        for _distance, ti, di in pairs:
            if ti in used_tracks or di in used_detections:
                continue
            used_tracks.add(ti)
            used_detections.add(di)
            assigned[ti] = di

        survivors: list[Track] = []
        for ti, track in enumerate(self._tracks):
            if ti in assigned:
                detection = detections[assigned[ti]]
                vx = (detection.x - track.x) / dt
                vy = (detection.y - track.y) / dt
                track.vx = self.velocity_alpha * vx + (1 - self.velocity_alpha) * track.vx
                track.vy = self.velocity_alpha * vy + (1 - self.velocity_alpha) * track.vy
                track.x, track.y = detection.x, detection.y
                track.hits += 1
                track.misses = 0
                track.age += 1
                track.confidence = min(0.99, 0.5 + 0.1 * track.hits)
            else:
                track.misses += 1
                track.age += 1
                track.x, track.y = predicted[ti]
                track.confidence *= 0.8
            if track.misses <= self.max_misses:
                survivors.append(track)

        for di, detection in enumerate(detections):
            if di in used_detections:
                continue
            self._next_id += 1
            survivors.append(
                Track(
                    track_id=f"trk_{self._next_id}",
                    label=detection.label,
                    x=detection.x,
                    y=detection.y,
                    confidence=detection.confidence,
                )
            )
        self._tracks = survivors
        return [track for track in self._tracks]

    def tracks(self) -> list[dict]:
        return [track.to_dict() for track in self._tracks]


# ---------------------------------------------------------------------- fusion
@dataclass
class Projection:
    u: float
    v: float
    depth_m: float
    in_image: bool


def project_point(point: tuple[float, float, float], intrinsics: CameraIntrinsics) -> Projection:
    """Project an ego-frame point (x forward, y left, z up) into the camera plane."""
    x, y, z = point
    # Camera optical frame: +Z forward, +X right, +Y down.
    cam_x, cam_y, cam_z = -y, -z, x
    if cam_z <= 0.1:
        return Projection(u=0.0, v=0.0, depth_m=cam_z, in_image=False)
    u = intrinsics.fx * cam_x / cam_z + intrinsics.cx
    v = intrinsics.fy * cam_y / cam_z + intrinsics.cy
    inside = 0.0 <= u < intrinsics.width and 0.0 <= v < intrinsics.height
    return Projection(u=u, v=v, depth_m=cam_z, in_image=inside)


def _uncertainty(projection: Projection, extent: tuple[float, float, float]) -> float:
    base = max(extent[0], extent[1]) / 2.0
    return round(max(0.25, base * 0.25 + 0.01 * projection.depth_m), 3)


def fuse_objects(
    *,
    frame_id: int,
    clusters: list[Cluster3D],
    detections: list[Detection2D],
    intrinsics: CameraIntrinsics,
    calibration_id: str,
    source: SourceKind = SourceKind.FIXTURE,
) -> dict:
    """Associate 3D clusters with 2D detections and attach provenance."""
    objects: list[FusedObject] = []
    matched_detections: set[str] = set()
    matched_clusters = 0

    for cluster in clusters:
        projection = project_point((cluster.x, cluster.y, cluster.z), intrinsics)
        match: Detection2D | None = None
        if projection.in_image:
            for detection in detections:
                if detection.detection_id in matched_detections:
                    continue
                x1, y1, x2, y2 = detection.bbox
                if x1 <= projection.u <= x2 and y1 <= projection.v <= y2:
                    match = detection
                    break
        if match is not None:
            matched_detections.add(match.detection_id)
            matched_clusters += 1
            objects.append(
                FusedObject(
                    object_id=f"fused_{frame_id}_{cluster.cluster_id}",
                    label=cluster.label,
                    x=cluster.x,
                    y=cluster.y,
                    z=cluster.z,
                    length=max(cluster.extent[0], 0.5),
                    width=max(cluster.extent[1], 0.5),
                    height=max(cluster.extent[2], 0.5),
                    status=FusionStatus.FUSED,
                    sensors=["camera", "lidar"],
                    confidence=round(min(cluster.confidence, match.confidence) * 1.1, 3),
                    uncertainty_m=_uncertainty(projection, cluster.extent),
                    provenance={
                        "camera_detection_id": match.detection_id,
                        "lidar_cluster_id": cluster.cluster_id,
                        "frame_id": frame_id,
                        "calibration_id": calibration_id,
                        "association_method": "centroid_in_bbox",
                        "source": source.value,
                        "position_available": True,
                    },
                )
            )
        else:
            objects.append(
                FusedObject(
                    object_id=f"lidar_{frame_id}_{cluster.cluster_id}",
                    label=cluster.label,
                    x=cluster.x,
                    y=cluster.y,
                    z=cluster.z,
                    length=max(cluster.extent[0], 0.5),
                    width=max(cluster.extent[1], 0.5),
                    height=max(cluster.extent[2], 0.5),
                    status=FusionStatus.LIDAR_ONLY,
                    sensors=["lidar"],
                    confidence=cluster.confidence,
                    uncertainty_m=_uncertainty(projection, cluster.extent),
                    provenance={
                        "camera_detection_id": None,
                        "lidar_cluster_id": cluster.cluster_id,
                        "frame_id": frame_id,
                        "calibration_id": calibration_id,
                        "association_method": "unmatched_lidar",
                        "source": source.value,
                        "position_available": True,
                    },
                )
            )

    for detection in detections:
        if detection.detection_id in matched_detections:
            continue
        objects.append(
            FusedObject(
                object_id=f"camera_{frame_id}_{detection.detection_id}",
                label=detection.label,
                x=None,
                y=None,
                z=None,
                length=None,
                width=None,
                height=None,
                status=FusionStatus.CAMERA_ONLY,
                sensors=["camera"],
                confidence=detection.confidence,
                uncertainty_m=None,
                provenance={
                    "camera_detection_id": detection.detection_id,
                    "lidar_cluster_id": None,
                    "frame_id": frame_id,
                    "calibration_id": calibration_id,
                    "association_method": "unmatched_camera",
                    "source": source.value,
                    "position_available": False,
                    "note": "monocular camera-only object; no metric 3D position",
                },
            )
        )

    counts = {
        FusionStatus.FUSED.value: sum(1 for o in objects if o.status == FusionStatus.FUSED),
        FusionStatus.LIDAR_ONLY.value: sum(
            1 for o in objects if o.status == FusionStatus.LIDAR_ONLY
        ),
        FusionStatus.CAMERA_ONLY.value: sum(
            1 for o in objects if o.status == FusionStatus.CAMERA_ONLY
        ),
    }
    return {
        "frame_id": frame_id,
        "objects": [obj.to_dict() for obj in objects],
        "status_counts": counts,
        "association": {
            "matches": matched_clusters,
            "clusters": len(clusters),
            "detections": len(detections),
            "precision": round(matched_clusters / max(1, len(detections)), 3),
            "recall": round(matched_clusters / max(1, len(clusters)), 3),
        },
        "sensors_used": sorted({sensor for obj in objects for sensor in obj.sensors}),
        "calibration_id": calibration_id,
        "source": source.value,
    }


def evaluate_against_truth(
    objects: list[dict],
    truth: list[tuple[float, float]],
    *,
    match_radius_m: float = 2.5,
) -> dict:
    """Evaluate positioned objects against simulation ground truth (evaluation only)."""
    positioned = [obj for obj in objects if obj.get("x") is not None and obj.get("y") is not None]
    matched_objects: set[int] = set()
    matched_truth = 0
    errors: list[float] = []
    for tx, ty in truth:
        best_index = None
        best_distance = None
        for index, obj in enumerate(positioned):
            if index in matched_objects:
                continue
            distance = math.hypot(obj["x"] - tx, obj["y"] - ty)
            if best_distance is None or distance < best_distance:
                best_distance, best_index = distance, index
        if best_index is not None and best_distance is not None and best_distance <= match_radius_m:
            matched_objects.add(best_index)
            matched_truth += 1
            errors.append(best_distance)
    precision = len(objects) and len(matched_objects) / max(1, len(positioned))
    recall = matched_truth / max(1, len(truth))
    return {
        "truth_count": len(truth),
        "positioned_objects": len(positioned),
        "matched": matched_truth,
        "precision": round(precision or 0.0, 3),
        "recall": round(recall, 3),
        "mean_error_m": round(sum(errors) / len(errors), 3) if errors else None,
        "match_radius_m": match_radius_m,
        "note": "Ground truth is used for evaluation only, never as detector input.",
    }
