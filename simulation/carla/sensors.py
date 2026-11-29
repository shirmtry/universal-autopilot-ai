"""CARLA RGB camera and LiDAR sensor wrappers.

Every measurement handled here comes from a live CARLA sensor callback. The
modules never synthesise frames: when no measurement exists, ``latest()``
returns ``None`` instead of placeholder data.
"""

from __future__ import annotations

from pathlib import Path

from simulation.carla.decode import (
    MeasurementError,
    camera_summary,
    encode_png,
    lidar_summary,
    write_npz,
    write_ply,
    write_points_metadata,
)
from simulation.carla.processing import LidarProcessor, RgbProcessor, build_intrinsics


class CarlaRgbCamera:
    kind = "camera"

    def __init__(
        self,
        adapter,
        parent_id: int,
        spec: dict,
        mount: dict | None = None,
        sensor_id: str = "camera_rgb_front",
    ):
        self.adapter = adapter
        self.parent_id = int(parent_id)
        self.spec = {
            "width": int(spec.get("width", 640)),
            "height": int(spec.get("height", 360)),
            "fov": float(spec.get("fov", 90.0)),
        }
        self.mount = mount or {"x": 1.6, "z": 1.4}
        self.sensor_id = sensor_id
        self.handle: int | None = None
        self.processor = RgbProcessor(self.spec["width"], self.spec["height"], self.spec["fov"])

    def attach(self) -> dict:
        result = self.adapter.attach_camera(
            self.parent_id,
            sensor_id=self.sensor_id,
            width=self.spec["width"],
            height=self.spec["height"],
            fov=self.spec["fov"],
            x=float(self.mount.get("x", 1.6)),
            z=float(self.mount.get("z", 1.4)),
        )
        self.handle = int(result["handle"])
        return self.describe()

    def describe(self) -> dict:
        intrinsics = build_intrinsics(self.spec["width"], self.spec["height"], self.spec["fov"])
        return {
            "sensor_id": self.sensor_id,
            "kind": self.kind,
            "handle": self.handle,
            "blueprint": "sensor.camera.rgb",
            "width": self.spec["width"],
            "height": self.spec["height"],
            "fov": self.spec["fov"],
            "intrinsics": intrinsics,
            "mount": dict(self.mount),
            "parent_actor_id": self.parent_id,
            "simulation_only": True,
        }

    def latest(self) -> dict | None:
        raw = self.adapter.latest_measurement(self.sensor_id)
        if raw is None:
            return None
        return self.decode(raw)

    def decode(self, raw) -> dict:
        width = int(getattr(raw, "width", self.spec["width"]))
        height = int(getattr(raw, "height", self.spec["height"]))
        data = bytes(getattr(raw, "raw_data", b"") or b"")
        if not data:
            raise MeasurementError("CARLA camera returned an empty frame.")
        frame = self.processor.process(raw)
        return {
            "sensor_id": self.sensor_id,
            "kind": self.kind,
            "frame": int(getattr(raw, "frame", -1)),
            "timestamp": float(getattr(raw, "timestamp", 0.0)),
            "width": width,
            "height": height,
            "fov": self.spec["fov"],
            "intrinsics": frame["intrinsics"],
            "summary": camera_summary(raw),
            "data_source": "carla_live",
            "simulation_only": True,
            "_rgb": frame["rgb"],
        }

    def save_png(self, frame: dict, directory: str | Path) -> str:
        if "_rgb" not in frame:
            raise MeasurementError("frame was not produced by this camera wrapper")
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"camera_{int(frame['frame']):06d}.png"
        path.write_bytes(encode_png(frame["width"], frame["height"], frame["_rgb"]))
        return str(path)


class CarlaLidarSensor:
    kind = "lidar"
    LABEL = "CARLA SIMULATED LIDAR MEASUREMENT"

    def __init__(
        self,
        adapter,
        parent_id: int,
        spec: dict,
        mount: dict | None = None,
        sensor_id: str = "lidar_top",
    ):
        self.adapter = adapter
        self.parent_id = int(parent_id)
        self.spec = {
            "channels": int(spec.get("channels", 16)),
            "range_m": float(spec.get("range_m", 30.0)),
            "points_per_second": int(spec.get("points_per_second", 60000)),
            "rotation_frequency": float(spec.get("rotation_frequency", 10.0)),
            "noise_stddev": float(spec.get("noise_stddev", 0.0)),
        }
        self.mount = mount or {"x": 0.0, "z": 2.2}
        self.sensor_id = sensor_id
        self.handle: int | None = None
        self.processor = LidarProcessor()

    def attach(self) -> dict:
        result = self.adapter.attach_lidar(
            self.parent_id,
            sensor_id=self.sensor_id,
            channels=self.spec["channels"],
            points_per_second=self.spec["points_per_second"],
            range_m=self.spec["range_m"],
            rotation_frequency=self.spec["rotation_frequency"],
            x=float(self.mount.get("x", 0.0)),
            z=float(self.mount.get("z", 2.2)),
        )
        self.handle = int(result["handle"])
        return self.describe()

    def describe(self) -> dict:
        return {
            "sensor_id": self.sensor_id,
            "kind": self.kind,
            "handle": self.handle,
            "blueprint": "sensor.lidar.ray_cast",
            "label": self.LABEL,
            "spec": dict(self.spec),
            "mount": dict(self.mount),
            "parent_actor_id": self.parent_id,
            "simulation_only": True,
        }

    def latest(self) -> dict | None:
        raw = self.adapter.latest_measurement(self.sensor_id)
        if raw is None:
            return None
        return self.decode(raw)

    def decode(self, raw) -> dict:
        cloud = self.processor.process(raw)
        return {
            "sensor_id": self.sensor_id,
            "kind": self.kind,
            "label": self.LABEL,
            "frame": cloud["frame"],
            "timestamp": cloud["timestamp"],
            "point_count": cloud["point_count"],
            "rejected_points": cloud["rejected"],
            "non_ground_count": cloud["non_ground_count"],
            "summary": lidar_summary(raw),
            "data_source": "carla_live",
            "simulation_only": True,
            "_points": cloud["points"],
        }

    def export(self, cloud: dict, directory: str | Path, stem: str | None = None) -> dict:
        if "_points" not in cloud:
            raise MeasurementError("cloud was not produced by this sensor wrapper")
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        stem = stem or f"lidar_{int(cloud['frame']):06d}"
        points = cloud["_points"]
        ply_path = directory / f"{stem}.ply"
        npz_path = directory / f"{stem}.npz"
        meta_path = directory / f"{stem}.json"
        write_ply(ply_path, points)
        write_npz(npz_path, points)
        write_points_metadata(
            meta_path,
            {
                "label": self.LABEL,
                "sensor_id": self.sensor_id,
                "frame": cloud["frame"],
                "timestamp": cloud["timestamp"],
                "point_count": cloud["point_count"],
                "rejected_points": cloud["rejected_points"],
                "coordinate_frame": "carla_unreal_x_forward_y_right_z_up",
                "spec": dict(self.spec),
            },
        )
        return {
            "ply": str(ply_path),
            "npz": str(npz_path),
            "json": str(meta_path),
            "point_count": len(points),
            "label": self.LABEL,
        }
