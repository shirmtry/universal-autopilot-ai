"""Frame-accurate camera/LiDAR synchronization keyed by CARLA frame IDs."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class SyncStats:
    matched: int = 0
    incomplete: int = 0
    missing_camera: int = 0
    missing_lidar: int = 0
    late: int = 0
    duplicates: int = 0
    out_of_order: int = 0
    evicted: int = 0

    def to_dict(self) -> dict:
        return dict(self.__dict__)


@dataclass
class SensorSynchronizationManager:
    tolerance_s: float = 0.02
    buffer_size: int = 120
    session_id: str = ""
    _camera: dict[int, dict] = field(default_factory=dict)
    _lidar: dict[int, dict] = field(default_factory=dict)
    _last_resolved: int = -1
    stats: SyncStats = field(default_factory=SyncStats)

    def ingress(self, kind: str, measurement: dict) -> dict:
        """Store a measurement ``{"frame", "timestamp", ...}`` keyed by frame ID."""
        frame = int(measurement.get("frame", -1))
        if frame < 0:
            raise ValueError("measurement has no frame id")
        buffer = self._camera if kind == "camera" else self._lidar
        if frame < self._last_resolved:
            self.stats.out_of_order += 1
        elif frame in buffer:
            self.stats.duplicates += 1
            return {"accepted": False, "reason": "duplicate_frame", "frame": frame}
        buffer[frame] = measurement
        while len(buffer) > self.buffer_size:
            oldest = min(buffer)
            buffer.pop(oldest, None)
            self.stats.evicted += 1
        return {"accepted": True, "frame": frame}

    def resolve(self, frame: int, simulation_timestamp: float) -> dict:
        """Match both sensors for ``frame`` and record completion status."""
        camera = self._camera.pop(frame, None)
        lidar = self._lidar.pop(frame, None)
        missing: list[str] = []
        if camera is None:
            missing.append("camera")
        if lidar is None:
            missing.append("lidar")
        delta = None
        if camera is not None and lidar is not None:
            delta = abs(float(camera["timestamp"]) - float(lidar["timestamp"]))
            self.stats.matched += 1
            if delta > self.tolerance_s:
                self.stats.late += 1
        else:
            self.stats.incomplete += 1
            if camera is None:
                self.stats.missing_camera += 1
            if lidar is None:
                self.stats.missing_lidar += 1
        self._last_resolved = max(self._last_resolved, frame)
        return {
            "session_id": self.session_id,
            "simulation_frame": frame,
            "simulation_timestamp": round(float(simulation_timestamp), 6),
            "camera_sensor_id": camera.get("sensor_id") if camera else None,
            "camera_frame": camera.get("frame") if camera else None,
            "camera_timestamp": camera.get("timestamp") if camera else None,
            "lidar_sensor_id": lidar.get("sensor_id") if lidar else None,
            "lidar_frame": lidar.get("frame") if lidar else None,
            "lidar_timestamp": lidar.get("timestamp") if lidar else None,
            "synchronization_status": "COMPLETE" if not missing else "INCOMPLETE",
            "time_delta": None if delta is None else round(delta, 6),
            "missing_sensors": missing,
            "stale_substitution": False,
        }

    def snapshot(self) -> dict:
        return {
            "session_id": self.session_id,
            "tolerance_s": self.tolerance_s,
            "buffer_size": self.buffer_size,
            "camera_buffer": len(self._camera),
            "lidar_buffer": len(self._lidar),
            "last_resolved_frame": self._last_resolved,
            "stats": self.stats.to_dict(),
        }
