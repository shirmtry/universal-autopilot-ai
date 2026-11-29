"""Typed V3 contracts for sensors, perception, tracking and fusion.

All contracts are simulation-only. ``source`` distinguishes local simulation from
live CARLA so a dashboard never presents one as the other.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class ModelStatus(StrEnum):
    NOT_INSTALLED = "NOT_INSTALLED"
    DEMONSTRATION = "DEMONSTRATION"
    TRAINED = "TRAINED"
    VALIDATED = "VALIDATED"


class SensorType(StrEnum):
    CAMERA_RGB = "camera_rgb"
    CAMERA_DEPTH = "camera_depth"
    CAMERA_SEMANTIC = "camera_semantic"
    CAMERA_INSTANCE = "camera_instance"
    LIDAR = "lidar"
    LIDAR_SEMANTIC = "lidar_semantic"

    @property
    def is_camera(self) -> bool:
        return self.value.startswith("camera")


class SourceKind(StrEnum):
    CARLA_LIVE = "carla_live"
    LOCAL_SIMULATION = "local_simulation"
    FIXTURE = "fixture"


class FusionStatus(StrEnum):
    FUSED = "fused"
    CAMERA_ONLY = "camera_only"
    LIDAR_ONLY = "lidar_only"
    UNASSOCIATED = "unassociated"


class SyncState(StrEnum):
    SYNCED = "synced"
    SINGLE_SENSOR = "single_sensor"
    PENDING = "pending"
    MISSING_CAMERA = "missing_camera"
    MISSING_LIDAR = "missing_lidar"
    TIMESTAMP_MISMATCH = "timestamp_mismatch"
    DUPLICATE = "duplicate"
    OUT_OF_ORDER = "out_of_order"
    STALE = "stale"
    DISCONNECTED = "disconnected"


class SensorHealthState(StrEnum):
    OK = "ok"
    DISCONNECTED = "disconnected"
    STALE = "stale"
    DEGRADED = "degraded"


@dataclass(frozen=True)
class CameraIntrinsics:
    width: int
    height: int
    fx: float
    fy: float
    cx: float
    cy: float
    fov_deg: float | None = None

    @classmethod
    def from_fov(cls, width: int, height: int, fov_deg: float = 90.0) -> "CameraIntrinsics":
        focal = width / (2.0 * math.tan(math.radians(fov_deg) / 2.0))
        return cls(
            width=width,
            height=height,
            fx=focal,
            fy=focal,
            cx=width / 2.0,
            cy=height / 2.0,
            fov_deg=fov_deg,
        )

    def to_dict(self) -> dict:
        return {
            "width": self.width,
            "height": self.height,
            "fx": round(self.fx, 4),
            "fy": round(self.fy, 4),
            "cx": round(self.cx, 4),
            "cy": round(self.cy, 4),
            "fov_deg": self.fov_deg,
        }


@dataclass
class SensorConfig:
    sensor_id: str
    sensor_type: SensorType
    parent_id: str
    position: tuple[float, float, float] = (0.0, 0.0, 0.0)
    rotation: tuple[float, float, float] = (0.0, 0.0, 0.0)
    width: int | None = None
    height: int | None = None
    fov_deg: float | None = None
    calibration_id: str = "calib_default"
    coordinate_frame: str = "ego"
    tick_hz: float = 10.0

    def to_dict(self) -> dict:
        return {
            "sensor_id": self.sensor_id,
            "sensor_type": self.sensor_type.value,
            "parent_id": self.parent_id,
            "position": list(self.position),
            "rotation": list(self.rotation),
            "width": self.width,
            "height": self.height,
            "fov_deg": self.fov_deg,
            "calibration_id": self.calibration_id,
            "coordinate_frame": self.coordinate_frame,
            "tick_hz": self.tick_hz,
        }


@dataclass
class SensorObservation:
    sensor_id: str
    sensor_type: SensorType
    frame_id: int
    simulation_timestamp: float
    capture_timestamp: float
    coordinate_frame: str
    calibration_id: str
    payload_reference: str | None = None
    source: SourceKind = SourceKind.FIXTURE
    width: int | None = None
    height: int | None = None
    point_count: int | None = None
    data: Any = None

    def to_dict(self, include_data: bool = False) -> dict:
        out = {
            "sensor_id": self.sensor_id,
            "sensor_type": self.sensor_type.value,
            "frame_id": self.frame_id,
            "simulation_timestamp": round(self.simulation_timestamp, 4),
            "capture_timestamp": round(self.capture_timestamp, 4),
            "coordinate_frame": self.coordinate_frame,
            "calibration_id": self.calibration_id,
            "payload_reference": self.payload_reference,
            "source": self.source.value,
            "width": self.width,
            "height": self.height,
            "point_count": self.point_count,
        }
        if include_data and self.data is not None:
            out["data"] = self.data
        return out


@dataclass
class Detection2D:
    detection_id: str
    label: str
    confidence: float
    bbox: tuple[float, float, float, float]  # x1, y1, x2, y2 in pixels
    sensor_id: str
    frame_id: int
    source: SourceKind = SourceKind.FIXTURE

    def to_dict(self) -> dict:
        return {
            "detection_id": self.detection_id,
            "label": self.label,
            "confidence": round(self.confidence, 3),
            "bbox": [round(v, 2) for v in self.bbox],
            "sensor_id": self.sensor_id,
            "frame_id": self.frame_id,
            "source": self.source.value,
        }


@dataclass
class Cluster3D:
    cluster_id: str
    label: str
    x: float
    y: float
    z: float
    extent: tuple[float, float, float]
    point_count: int
    confidence: float
    sensor_id: str
    frame_id: int
    source: SourceKind = SourceKind.FIXTURE

    def to_dict(self) -> dict:
        return {
            "cluster_id": self.cluster_id,
            "label": self.label,
            "x": round(self.x, 3),
            "y": round(self.y, 3),
            "z": round(self.z, 3),
            "extent": [round(v, 3) for v in self.extent],
            "point_count": self.point_count,
            "confidence": round(self.confidence, 3),
            "sensor_id": self.sensor_id,
            "frame_id": self.frame_id,
            "source": self.source.value,
        }


@dataclass
class Track:
    track_id: str
    label: str
    x: float
    y: float
    vx: float = 0.0
    vy: float = 0.0
    hits: int = 1
    misses: int = 0
    age: int = 1
    confidence: float = 0.5

    @property
    def speed_mps(self) -> float:
        return math.hypot(self.vx, self.vy)

    def to_dict(self) -> dict:
        return {
            "track_id": self.track_id,
            "label": self.label,
            "x": round(self.x, 3),
            "y": round(self.y, 3),
            "vx": round(self.vx, 3),
            "vy": round(self.vy, 3),
            "speed_mps": round(self.speed_mps, 3),
            "hits": self.hits,
            "misses": self.misses,
            "age": self.age,
            "confidence": round(self.confidence, 3),
        }


@dataclass
class FusedObject:
    object_id: str
    x: float | None
    y: float | None
    z: float | None
    length: float | None
    width: float | None
    height: float | None
    status: FusionStatus
    provenance: dict
    confidence: float
    uncertainty_m: float | None
    sensors: list[str] = field(default_factory=list)
    label: str = "object"

    def to_dict(self) -> dict:
        def _r(value: float | None, digits: int = 3) -> float | None:
            return None if value is None else round(value, digits)

        return {
            "object_id": self.object_id,
            "label": self.label,
            "x": _r(self.x),
            "y": _r(self.y),
            "z": _r(self.z),
            "length": _r(self.length),
            "width": _r(self.width),
            "height": _r(self.height),
            "status": self.status.value,
            "sensors": list(self.sensors),
            "confidence": round(self.confidence, 3),
            "uncertainty_m": _r(self.uncertainty_m),
            "provenance": self.provenance,
        }
