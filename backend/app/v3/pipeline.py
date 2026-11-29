"""Shared V3 perception pipeline used by live sessions and headless benchmarks.

The local simulator has no camera renderer, so this pipeline runs a declared
*LiDAR-only* session: points are derived from simulator actor geometry and are
always labelled ``local_simulation``. They are not a CARLA capture. Camera output
is explicitly unavailable until a real camera source is provided.
"""

from __future__ import annotations

import math

from backend.app.v3.contracts import (
    CameraIntrinsics,
    SensorType,
    SourceKind,
    SyncState,
)
from backend.app.v3.perception import (
    CameraPerception,
    LidarPerception,
    ObjectTracker,
    evaluate_against_truth,
    fuse_objects,
)
from backend.app.v3.sensors import (
    SensorSynchronizer,
    SyncConfig,
    downsample_points,
    make_observation,
)

LIDAR_SENSOR_ID = "lidar_top"
MAX_STREAM_POINTS = 600
GROUND_Z_EGO = -1.4
CALIBRATION_ID = "calib_local_lidar_only"
SENSOR_LIMITATION_NOTE = (
    "LiDAR points are synthesized from local simulator actor geometry and labelled "
    "local_simulation; they are not a CARLA sensor capture. No camera stream exists "
    "in the local simulator."
)


def ego_frame(ego: dict, world_x: float, world_y: float) -> tuple[float, float]:
    """Transform a world position into the ego frame (x forward, y left)."""
    dx = world_x - float(ego["x"])
    dy = world_y - float(ego["y"])
    heading = float(ego["heading"])
    cos_h, sin_h = math.cos(heading), math.sin(heading)
    return dx * cos_h + dy * sin_h, -dx * sin_h + dy * cos_h


def synthesize_lidar_points(
    ego: dict,
    actors: list[dict],
    *,
    max_range_m: float = 80.0,
    ground_points: int = 90,
) -> list[tuple[float, float, float, float]]:
    """Deterministic synthetic LiDAR cloud from simulator actor geometry.

    Ground returns sit below ``GROUND_Z_EGO`` so the perception ground filter has
    something real to remove. Actor returns trace each bounding box perimeter.
    """
    points: list[tuple[float, float, float, float]] = []
    for index in range(ground_points):
        angle = 2.0 * math.pi * index / ground_points
        radius = 9.0 + (index % 6) * 12.0
        points.append(
            (round(radius * math.cos(angle), 3), round(radius * math.sin(angle), 3), -1.65, 0.1)
        )
    for actor in actors:
        half_length = max(float(actor.get("length", 4.0)) / 2.0, 0.25)
        half_width = max(float(actor.get("width", 1.8)) / 2.0, 0.25)
        heading = float(actor.get("heading", 0.0))
        cos_a, sin_a = math.cos(heading), math.sin(heading)
        length = half_length * 2.0
        steps = max(2, math.ceil(length))
        long_samples = [
            -half_length + length * index / steps for index in range(steps + 1)
        ]
        samples: list[tuple[float, float]] = [
            (u, v) for u in long_samples for v in (-half_width, half_width)
        ]
        samples += [(-half_length, 0.0), (half_length, 0.0)]
        for u, v in samples:
            world_x = float(actor["x"]) + u * cos_a - v * sin_a
            world_y = float(actor["y"]) + u * sin_a + v * cos_a
            fx, fy = ego_frame(ego, world_x, world_y)
            if math.hypot(fx, fy) > max_range_m:
                continue
            for z in (0.35, 1.15):
                points.append((round(fx, 3), round(fy, 3), z, 1.0))
    return points


def ground_truth_positions(ego: dict, actors: list[dict]) -> list[tuple[float, float]]:
    """Actor centres in the ego frame, for evaluation only (never detector input)."""
    return [ego_frame(ego, float(actor["x"]), float(actor["y"])) for actor in actors]


class V3PerceptionPipeline:
    """LiDAR-only perception, tracking and fusion-diagnostic pipeline."""

    model_status = "DEMONSTRATION"

    def __init__(
        self,
        *,
        cell_size: float = 1.5,
        min_points: int = 3,
        max_range_m: float = 80.0,
    ):
        self.lidar = LidarPerception(
            cell_size=cell_size, min_points=min_points, max_range_m=max_range_m
        )
        self.camera = CameraPerception()
        self.tracker = ObjectTracker()
        self.sync = SensorSynchronizer(SyncConfig(require_camera=False))
        self.intrinsics = CameraIntrinsics.from_fov(640, 360, 90.0)
        self.calibration_id = CALIBRATION_ID
        self.lidar_down = False

    def describe(self) -> dict:
        return {
            "sensor_mode": "lidar_only",
            "source": SourceKind.LOCAL_SIMULATION.value,
            "lidar": self.lidar.describe(),
            "camera": {
                **self.camera.describe(),
                "available": False,
                "reason": (
                    "The local simulator has no camera renderer; live camera ingestion "
                    "requires a CARLA host that passed the hardware gate."
                ),
            },
            "fusion": {
                "method": "centroid_in_bbox_v1",
                "statuses": ["fused", "camera_only", "lidar_only"],
                "note": "Fused status requires both sensors; lidar-only sessions stay lidar_only.",
            },
        }

    def reset(self) -> None:
        self.tracker.reset()
        self.sync.reset()
        self.lidar_down = False

    def process(
        self,
        frame: dict,
        *,
        frame_id: int,
        dt: float,
        source: SourceKind = SourceKind.LOCAL_SIMULATION,
    ) -> dict:
        ego = frame["ego"]
        actors = frame["actors"]
        lidar_health = frame.get("sensor_health", {}).get("lidar", {})
        lidar_healthy = bool(lidar_health.get("healthy", True))
        if lidar_healthy and self.lidar_down:
            self.sync.reconnect("lidar")
            self.lidar_down = False
        elif not lidar_healthy and not self.lidar_down:
            self.sync.mark_disconnected("lidar")
            self.lidar_down = True

        if lidar_healthy:
            points = synthesize_lidar_points(ego, actors, max_range_m=self.lidar.max_range_m)
        else:
            points = []
        observation = make_observation(
            sensor_id=LIDAR_SENSOR_ID,
            sensor_type=SensorType.LIDAR,
            frame_id=frame_id,
            simulation_timestamp=float(frame["sim_time"]),
            calibration_id=self.calibration_id,
            source=source,
            point_count=len(points),
        )
        if lidar_healthy:
            sync_result = self.sync.push(observation)
        else:
            sync_result = {
                "accepted": False,
                "frame_id": frame_id,
                "state": SyncState.MISSING_LIDAR.value,
                "pair": None,
                "usable": False,
                "reason": "LiDAR sensor reported unhealthy; no frame was produced.",
            }
        clusters = self.lidar.detect(
            observation, points, source=source, ground_z=GROUND_Z_EGO
        )
        tracks = self.tracker.update(clusters, dt)
        detections = self.camera.detect()
        fusion = fuse_objects(
            frame_id=frame_id,
            clusters=clusters,
            detections=detections,
            intrinsics=self.intrinsics,
            calibration_id=self.calibration_id,
            source=source,
        )
        evaluation = evaluate_against_truth(
            fusion["objects"], ground_truth_positions(ego, actors)
        )
        return {
            "points": points,
            "stream_points": downsample_points(points, MAX_STREAM_POINTS),
            "observation": observation.to_dict(),
            "sync": sync_result,
            "clusters": [cluster.to_dict() for cluster in clusters],
            "tracks": [track.to_dict() for track in tracks],
            "fusion": fusion,
            "evaluation": evaluation,
            "camera": self.describe()["camera"],
            "sensor_health": self.sensor_health(),
        }

    def sensor_health(self) -> dict:
        health = self.sync.health()
        lidar_state = health["lidar"]["state"]
        return {
            "lidar": {
                "available": True,
                "healthy": lidar_state == "ok",
                "state": lidar_state,
                "last_frame": health["lidar"]["last_frame"],
            },
            "camera": {
                "available": False,
                "healthy": False,
                "state": "unavailable",
                "reason": "No camera renderer in the local simulator.",
            },
        }