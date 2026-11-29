"""Sensor decoding, frame synchronization and dataset storage (simulation-only).

Decoders operate on raw CARLA sensor buffers but never require the ``carla``
package, so they are unit-testable offline. The synchronizer refuses to silently
combine observations from different frames or mismatched timestamps.
"""

from __future__ import annotations

import json
import math
import shutil
import sys
from array import array
from dataclasses import dataclass, field
from pathlib import Path

from backend.app.v3.contracts import (
    SensorHealthState,
    SensorObservation,
    SensorType,
    SourceKind,
    SyncState,
)

CAMERA_BYTES_PER_PIXEL = 4


class DatasetLimitExceeded(RuntimeError):
    """Raised when a dataset would exceed its configured byte budget."""


# --------------------------------------------------------------------- decoding
def decode_bgra_to_rgb(raw: bytes, width: int, height: int) -> bytes:
    """Convert a CARLA BGRA image buffer into packed RGB bytes."""
    expected = width * height * CAMERA_BYTES_PER_PIXEL
    if len(raw) != expected:
        raise ValueError(f"expected {expected} bytes for {width}x{height} BGRA, got {len(raw)}")
    out = bytearray(width * height * 3)
    src = 0
    dst = 0
    for _ in range(width * height):
        out[dst] = raw[src + 2]
        out[dst + 1] = raw[src + 1]
        out[dst + 2] = raw[src]
        src += CAMERA_BYTES_PER_PIXEL
        dst += 3
    return bytes(out)


def decode_depth_bgra(raw: bytes, width: int, height: int) -> list[float]:
    """Decode CARLA depth images (BGRA) into metres per pixel."""
    expected = width * height * CAMERA_BYTES_PER_PIXEL
    if len(raw) != expected:
        raise ValueError(f"expected {expected} bytes for {width}x{height} depth, got {len(raw)}")
    scale = 1000.0 / (256.0**3 - 1.0)
    depths: list[float] = []
    for index in range(0, len(raw), CAMERA_BYTES_PER_PIXEL):
        value = raw[index] + (raw[index + 1] << 8) + (raw[index + 2] << 16)
        depths.append(value * scale)
    return depths


def decode_semantic_tags(raw: bytes, width: int, height: int) -> list[tuple[int, int, int]]:
    """Decode a semantic-segmentation buffer into RGB tag tuples per pixel."""
    expected = width * height * CAMERA_BYTES_PER_PIXEL
    if len(raw) != expected:
        raise ValueError(f"expected {expected} bytes for {width}x{height} semantic, got {len(raw)}")
    tags: list[tuple[int, int, int]] = []
    for index in range(0, len(raw), CAMERA_BYTES_PER_PIXEL):
        tags.append((raw[index], raw[index + 1], raw[index + 2]))
    return tags


def decode_lidar_points(raw: bytes) -> list[tuple[float, float, float, float]]:
    """Decode a CARLA LiDAR buffer (float32 x, y, z, intensity per point)."""
    stride = 4 * 4
    if len(raw) % stride != 0:
        raise ValueError(f"LiDAR buffer length {len(raw)} is not a multiple of {stride}")
    values = array("f")
    values.frombytes(raw)
    if sys.byteorder == "big":
        values.byteswap()
    points: list[tuple[float, float, float, float]] = []
    for index in range(0, len(values), 4):
        points.append(
            (
                float(values[index]),
                float(values[index + 1]),
                float(values[index + 2]),
                float(values[index + 3]),
            )
        )
    return points


def encode_lidar_points(points: list[tuple[float, float, float, float]]) -> bytes:
    """Encode points as little-endian float32 x, y, z, intensity."""
    flat = array("f")
    for point in points:
        flat.extend(point[:4])
    if sys.byteorder == "big":
        flat.byteswap()
    return flat.tobytes()


def filter_points(
    points: list[tuple[float, float, float, float]],
    max_range_m: float = 120.0,
    ground_z: float | None = None,
) -> list[tuple[float, float, float, float]]:
    """Drop non-finite, out-of-range and (optionally) ground points."""
    kept = []
    for x, y, z, intensity in points:
        if not all(math.isfinite(v) for v in (x, y, z, intensity)):
            continue
        if intensity < 0.0:
            continue
        if math.sqrt(x * x + y * y + z * z) > max_range_m:
            continue
        if ground_z is not None and z < ground_z:
            continue
        kept.append((x, y, z, intensity))
    return kept


def downsample_points(
    points: list[tuple[float, float, float, float]], max_points: int
) -> list[tuple[float, float, float, float]]:
    """Deterministic stride down-sampling that bounds payload size."""
    if max_points <= 0:
        return []
    if len(points) <= max_points:
        return list(points)
    step = math.ceil(len(points) / max_points)
    return points[::step][:max_points]


# ------------------------------------------------------------- synchronization
@dataclass
class SyncConfig:
    camera_sensor_id: str = "camera_rgb_front"
    lidar_sensor_id: str = "lidar_top"
    timestamp_tolerance_s: float = 0.05
    sensor_timeout_s: float = 1.0
    # A declared single-sensor session (e.g. local LiDAR-only simulation) accepts
    # frames immediately and reports them as ``single_sensor`` rather than
    # pretending the missing sensor was synchronized.
    require_camera: bool = True
    require_lidar: bool = True


@dataclass
class SyncError:
    frame_id: int
    sensor_id: str | None
    state: SyncState
    message: str
    simulation_timestamp: float

    def to_dict(self) -> dict:
        return {
            "frame_id": self.frame_id,
            "sensor_id": self.sensor_id,
            "state": self.state.value,
            "message": self.message,
            "simulation_timestamp": round(self.simulation_timestamp, 4),
        }


@dataclass
class _PendingFrame:
    frame_id: int
    first_timestamp: float
    observations: dict[str, SensorObservation] = field(default_factory=dict)


class SensorSynchronizer:
    """Frame-matched camera↔LiDAR synchronization with explicit failure states."""

    def __init__(self, config: SyncConfig | None = None):
        self.config = config or SyncConfig()
        self._pending: dict[int, _PendingFrame] = {}
        self._seen: dict[int, set[str]] = {}
        self._last_frame: dict[str, int] = {}
        self._last_timestamp: dict[str, float] = {}
        self._disconnected: set[str] = set()
        self._errors: list[SyncError] = []
        self._health: dict[str, dict] = {name: self._health_entry() for name in ("camera", "lidar")}
        self._synced_frames = 0
        self._matched: dict | None = None

    @staticmethod
    def _health_entry() -> dict:
        return {
            "state": SensorHealthState.OK.value,
            "last_frame": None,
            "last_timestamp": None,
            "errors": 0,
        }

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _bucket(observation: SensorObservation) -> str:
        return "camera" if observation.sensor_type.is_camera else "lidar"

    def _error(
        self, frame_id: int, sensor_id: str | None, state: SyncState, message: str, ts: float
    ) -> None:
        self._errors.append(SyncError(frame_id, sensor_id, state, message, ts))
        if sensor_id and sensor_id in self._health:
            self._health[sensor_id]["errors"] += 1

    # --------------------------------------------------------------------- push
    def push(self, observation: SensorObservation) -> dict:
        bucket = self._bucket(observation)
        sensor_id = observation.sensor_id
        if bucket in self._disconnected or sensor_id in self._disconnected:
            self._error(
                observation.frame_id,
                bucket,
                SyncState.DISCONNECTED,
                f"{bucket} sensor is disconnected; observation rejected.",
                observation.simulation_timestamp,
            )
            return self._reject(observation, SyncState.DISCONNECTED)

        seen = self._seen.setdefault(observation.frame_id, set())
        if bucket in seen:
            self._health[bucket]["state"] = SensorHealthState.DEGRADED.value
            self._error(
                observation.frame_id,
                bucket,
                SyncState.DUPLICATE,
                f"duplicate {bucket} frame {observation.frame_id}",
                observation.simulation_timestamp,
            )
            return self._reject(observation, SyncState.DUPLICATE)

        last = self._last_frame.get(bucket)
        if last is not None and observation.frame_id <= last:
            self._error(
                observation.frame_id,
                bucket,
                SyncState.OUT_OF_ORDER,
                f"late {bucket} frame {observation.frame_id} after {last}",
                observation.simulation_timestamp,
            )
            return self._reject(observation, SyncState.OUT_OF_ORDER)

        seen.add(bucket)
        self._last_frame[bucket] = observation.frame_id
        self._last_timestamp[bucket] = observation.simulation_timestamp
        self._health[bucket].update(
            {
                "state": SensorHealthState.OK.value,
                "last_frame": observation.frame_id,
                "last_timestamp": round(observation.simulation_timestamp, 4),
            }
        )
        frame = self._pending.setdefault(
            observation.frame_id,
            _PendingFrame(observation.frame_id, observation.simulation_timestamp),
        )
        frame.observations[bucket] = observation
        return self._resolve(frame)

    def _resolve(self, frame: _PendingFrame) -> dict:
        camera = frame.observations.get("camera")
        lidar = frame.observations.get("lidar")
        if camera is None and lidar is not None and not self.config.require_camera:
            return self._single_sensor(frame, lidar, "lidar_only")
        if lidar is None and camera is not None and not self.config.require_lidar:
            return self._single_sensor(frame, camera, "camera_only")
        if camera is None:
            return {
                "accepted": True,
                "frame_id": frame.frame_id,
                "state": SyncState.PENDING.value,
                "pair": None,
                "usable": False,
            }
        if lidar is None:
            return {
                "accepted": True,
                "frame_id": frame.frame_id,
                "state": SyncState.PENDING.value,
                "pair": None,
                "usable": False,
            }
        delta = abs(camera.simulation_timestamp - lidar.simulation_timestamp)
        if camera.calibration_id != lidar.calibration_id:
            state = SyncState.TIMESTAMP_MISMATCH
            self._error(
                frame.frame_id,
                None,
                state,
                "calibration ids differ between camera and lidar",
                max(camera.simulation_timestamp, lidar.simulation_timestamp),
            )
            usable = False
        elif delta > self.config.timestamp_tolerance_s:
            state = SyncState.TIMESTAMP_MISMATCH
            self._error(
                frame.frame_id,
                None,
                state,
                f"timestamp delta {delta:.4f}s exceeds tolerance "
                f"{self.config.timestamp_tolerance_s:.4f}s",
                max(camera.simulation_timestamp, lidar.simulation_timestamp),
            )
            usable = False
        else:
            state = SyncState.SYNCED
            usable = True
            self._synced_frames += 1
        pair = {
            "frame_id": frame.frame_id,
            "camera": camera.to_dict(),
            "lidar": lidar.to_dict(),
            "timestamp_delta_s": round(delta, 5),
            "calibration_id": camera.calibration_id,
            "state": state.value,
            "usable": usable,
        }
        self._pending.pop(frame.frame_id, None)
        self._seen.pop(frame.frame_id, None)
        if usable:
            self._matched = pair
        return {
            "accepted": True,
            "frame_id": frame.frame_id,
            "state": state.value,
            "pair": pair,
            "usable": usable,
        }

    def _single_sensor(
        self, frame: _PendingFrame, observation: SensorObservation, mode: str
    ) -> dict:
        pair = {
            "frame_id": frame.frame_id,
            "camera": None if mode == "lidar_only" else observation.to_dict(),
            "lidar": observation.to_dict() if mode == "lidar_only" else None,
            "timestamp_delta_s": 0.0,
            "calibration_id": observation.calibration_id,
            "state": SyncState.SINGLE_SENSOR.value,
            "usable": True,
            "mode": mode,
            "note": "Single-sensor session; the second sensor was never declared available.",
        }
        self._pending.pop(frame.frame_id, None)
        self._seen.pop(frame.frame_id, None)
        self._synced_frames += 1
        self._matched = pair
        return {
            "accepted": True,
            "frame_id": frame.frame_id,
            "state": SyncState.SINGLE_SENSOR.value,
            "pair": pair,
            "usable": True,
        }

    def _reject(self, observation: SensorObservation, state: SyncState) -> dict:
        return {
            "accepted": False,
            "frame_id": observation.frame_id,
            "state": state.value,
            "pair": None,
            "usable": False,
        }

    # --------------------------------------------------------------------- tick
    def tick(self, now_s: float) -> list[dict]:
        events: list[dict] = []
        for frame_id in list(self._pending):
            frame = self._pending[frame_id]
            if now_s - frame.first_timestamp <= self.config.sensor_timeout_s:
                continue
            missing = "camera" if "camera" not in frame.observations else "lidar"
            state = SyncState.MISSING_CAMERA if missing == "camera" else SyncState.MISSING_LIDAR
            self._health[missing]["state"] = SensorHealthState.STALE.value
            self._error(
                frame_id,
                missing,
                state,
                f"{missing} frame {frame_id} missing after "
                f"{now_s - frame.first_timestamp:.3f}s",
                now_s,
            )
            events.append(
                {"frame_id": frame_id, "state": state.value, "missing": missing, "timestamp": now_s}
            )
            self._pending.pop(frame_id, None)

        for bucket in ("camera", "lidar"):
            last_ts = self._last_timestamp.get(bucket)
            if bucket in self._disconnected:
                self._health[bucket]["state"] = SensorHealthState.DISCONNECTED.value
                continue
            if last_ts is not None and now_s - last_ts > self.config.sensor_timeout_s:
                if self._health[bucket]["state"] == SensorHealthState.OK.value:
                    self._health[bucket]["state"] = SensorHealthState.STALE.value
                    self._error(
                        self._last_frame.get(bucket, -1),
                        bucket,
                        SyncState.STALE,
                        f"{bucket} sensor exceeded timeout",
                        now_s,
                    )
        return events

    # ------------------------------------------------------------------ control
    def mark_disconnected(self, bucket: str) -> None:
        self._disconnected.add(bucket)
        self._health[bucket]["state"] = SensorHealthState.DISCONNECTED.value
        self._error(-1, bucket, SyncState.DISCONNECTED, f"{bucket} sensor disconnected", 0.0)

    def reconnect(self, bucket: str) -> None:
        self._disconnected.discard(bucket)
        self._health[bucket]["state"] = SensorHealthState.OK.value

    def reset(self) -> None:
        self._pending.clear()
        self._seen.clear()
        self._last_frame.clear()
        self._last_timestamp.clear()
        self._disconnected.clear()
        self._errors.clear()
        self._health = {name: self._health_entry() for name in ("camera", "lidar")}
        self._synced_frames = 0
        self._matched = None

    # ------------------------------------------------------------------ reports
    def health(self) -> dict:
        return {name: dict(entry) for name, entry in self._health.items()}

    def errors(self) -> list[dict]:
        return [error.to_dict() for error in self._errors]

    def matched(self) -> dict | None:
        return self._matched

    def pending_frames(self) -> list[int]:
        return sorted(self._pending)

    def stats(self) -> dict:
        errors = self.errors()
        by_state: dict[str, int] = {}
        for error in errors:
            by_state[error["state"]] = by_state.get(error["state"], 0) + 1
        return {
            "synced_frames": self._synced_frames,
            "error_count": len(errors),
            "errors_by_state": by_state,
            "pending_frames": self.pending_frames(),
            "health": self.health(),
        }


# ------------------------------------------------------------------ storage
class SensorStore:
    """Bounded on-disk storage for raw sensor evidence (never a public asset)."""

    def __init__(self, root: Path, run_id: str, max_bytes: int = 20_000_000):
        self.run_dir = Path(root) / "generated" / run_id
        self.max_bytes = max_bytes
        self._bytes = 0
        self._files = 0

    def _write(self, relative: str, payload: bytes, metadata: dict) -> Path:
        if len(payload) > self.max_bytes:
            raise DatasetLimitExceeded(
                f"payload {len(payload)} bytes exceeds dataset budget {self.max_bytes}"
            )
        if self._bytes + len(payload) > self.max_bytes:
            raise DatasetLimitExceeded(
                f"dataset would exceed budget {self.max_bytes} bytes; dropping frame"
            )
        path = self.run_dir / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)
        path.with_suffix(path.suffix + ".json").write_text(
            json.dumps(metadata, indent=2), encoding="utf-8"
        )
        self._bytes += len(payload)
        self._files += 1
        return path

    def save_camera(self, observation: SensorObservation, rgb_bytes: bytes) -> Path:
        name = f"camera/frame_{observation.frame_id:06d}.rgb"
        observation.payload_reference = str(self.run_dir / name)
        return self._write(name, rgb_bytes, observation.to_dict())

    def save_lidar(self, observation: SensorObservation, points: list[tuple]) -> Path:
        name = f"lidar/frame_{observation.frame_id:06d}.bin"
        observation.payload_reference = str(self.run_dir / name)
        return self._write(name, encode_lidar_points(points), observation.to_dict())

    def save_metadata(self, name: str, payload: dict) -> Path:
        path = self.run_dir / "metadata" / f"{name}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        data = json.dumps(payload, indent=2).encode("utf-8")
        if self._bytes + len(data) > self.max_bytes:
            raise DatasetLimitExceeded("metadata would exceed dataset budget")
        path.write_bytes(data)
        self._bytes += len(data)
        self._files += 1
        return path

    def summary(self) -> dict:
        return {
            "run_id": self.run_dir.name,
            "files": self._files,
            "bytes": self._bytes,
            "max_bytes": self.max_bytes,
            "root": str(self.run_dir),
        }

    def cleanup(self) -> None:
        if self.run_dir.exists():
            shutil.rmtree(self.run_dir)
        self._bytes = 0
        self._files = 0


def make_observation(
    *,
    sensor_id: str,
    sensor_type: SensorType,
    frame_id: int,
    simulation_timestamp: float,
    capture_timestamp: float | None = None,
    calibration_id: str = "calib_default",
    source: SourceKind = SourceKind.FIXTURE,
    width: int | None = None,
    height: int | None = None,
    point_count: int | None = None,
    data: object = None,
) -> SensorObservation:
    return SensorObservation(
        sensor_id=sensor_id,
        sensor_type=sensor_type,
        frame_id=frame_id,
        simulation_timestamp=simulation_timestamp,
        capture_timestamp=simulation_timestamp if capture_timestamp is None else capture_timestamp,
        coordinate_frame="ego",
        calibration_id=calibration_id,
        source=source,
        width=width,
        height=height,
        point_count=point_count,
        data=data,
    )
