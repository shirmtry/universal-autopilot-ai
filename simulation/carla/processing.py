"""Sensor processing and coordinate conversion for CARLA measurements.

CARLA uses the Unreal Engine frame: X forward, Y right, Z up. The internal
simulator/planner uses X forward, Y left, Z up, so the documented conversion is
``(x, y, z) -> (x, -y, z)``. No undocumented sign inversion is applied anywhere.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from simulation.carla.decode import MeasurementError, bgra_to_rgb, decode_lidar

COORDINATE_CONVENTION = {
    "carla": {"x": "forward", "y": "right", "z": "up", "engine": "Unreal Engine 5"},
    "internal": {"x": "forward", "y": "left", "z": "up"},
    "conversion": "internal = (x, -y, z)",
}


def unreal_to_internal(point: tuple[float, float, float]) -> tuple[float, float, float]:
    x, y, z = point
    return (float(x), -float(y), float(z))


def internal_to_unreal(point: tuple[float, float, float]) -> tuple[float, float, float]:
    x, y, z = point
    return (float(x), -float(y), float(z))


def rotate_yaw(point: tuple[float, float, float], yaw_deg: float) -> tuple[float, float, float]:
    yaw = math.radians(yaw_deg)
    x, y, z = point
    return (x * math.cos(yaw) - y * math.sin(yaw), x * math.sin(yaw) + y * math.cos(yaw), z)


def apply_transform(
    point: tuple[float, float, float],
    translation: tuple[float, float, float] = (0.0, 0.0, 0.0),
    yaw_deg: float = 0.0,
) -> tuple[float, float, float]:
    rotated = rotate_yaw(point, yaw_deg)
    return (
        rotated[0] + translation[0],
        rotated[1] + translation[1],
        rotated[2] + translation[2],
    )


def build_intrinsics(width: int, height: int, fov_deg: float) -> dict:
    focal = (width / 2.0) / math.tan(math.radians(fov_deg) / 2.0)
    return {"fx": focal, "fy": focal, "cx": width / 2.0, "cy": height / 2.0}


def project_to_pixel(
    point: tuple[float, float, float],
    intrinsics: dict,
    extrinsic_translation: tuple[float, float, float] = (0.0, 0.0, 0.0),
    extrinsic_yaw_deg: float = 0.0,
) -> dict | None:
    """Project a camera-frame point; returns ``None`` for points behind the camera."""
    dx = point[0] - extrinsic_translation[0]
    dy = point[1] - extrinsic_translation[1]
    dz = point[2] - extrinsic_translation[2]
    yaw = math.radians(-extrinsic_yaw_deg)
    x = dx * math.cos(yaw) - dy * math.sin(yaw)
    y = dx * math.sin(yaw) + dy * math.cos(yaw)
    z = dz
    if x <= 1e-6:
        return None
    return {
        "u": round(intrinsics["fx"] * (y / x) + intrinsics["cx"], 3),
        "v": round(intrinsics["fy"] * (-z / x) + intrinsics["cy"], 3),
        "depth_m": round(x, 3),
    }


@dataclass
class RgbProcessor:
    width: int
    height: int
    fov: float

    def process(self, measurement) -> dict:
        raw = bytes(getattr(measurement, "raw_data", b"") or b"")
        rgb = bgra_to_rgb(raw, self.width, self.height)
        return {
            "frame": int(getattr(measurement, "frame", -1)),
            "timestamp": float(getattr(measurement, "timestamp", 0.0)),
            "width": self.width,
            "height": self.height,
            "rgb": rgb,
            "intrinsics": build_intrinsics(self.width, self.height, self.fov),
        }

    @staticmethod
    def resize_nearest(
        rgb: bytes, width: int, height: int, out_width: int, out_height: int
    ) -> bytes:
        if out_width <= 0 or out_height <= 0:
            raise MeasurementError("resize target must be positive")
        out = bytearray(out_width * out_height * 3)
        for row in range(out_height):
            src_row = min(height - 1, int(row * height / out_height))
            for col in range(out_width):
                src_col = min(width - 1, int(col * width / out_width))
                src = (src_row * width + src_col) * 3
                dst = (row * out_width + col) * 3
                out[dst : dst + 3] = rgb[src : src + 3]
        return bytes(out)


@dataclass
class LidarProcessor:
    min_range_m: float = 0.5
    ground_z_m: float = -1.6

    def process(self, measurement) -> dict:
        points = decode_lidar(bytes(getattr(measurement, "raw_data", b"") or b""))
        finite = [p for p in points if all(math.isfinite(v) for v in p)]
        return {
            "frame": int(getattr(measurement, "frame", -1)),
            "timestamp": float(getattr(measurement, "timestamp", 0.0)),
            "points": finite,
            "point_count": len(finite),
            "rejected": len(points) - len(finite),
            "non_ground": [p for p in finite if p[2] > self.ground_z_m],
            "non_ground_count": sum(1 for p in finite if p[2] > self.ground_z_m),
        }

    @staticmethod
    def downsample(
        points: list[tuple[float, float, float, float]], max_points: int = 2000
    ) -> list[tuple[float, float, float, float]]:
        if max_points <= 0 or len(points) <= max_points:
            return list(points)
        stride = max(1, len(points) // max_points)
        return points[::stride][:max_points]
