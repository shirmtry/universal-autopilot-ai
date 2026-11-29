"""Tests for V3 sensor decoding, synchronization and dataset storage."""

from __future__ import annotations

import math

import pytest

from backend.app.v3.contracts import SensorType, SourceKind, SyncState
from backend.app.v3.sensors import (
    DatasetLimitExceeded,
    SensorStore,
    SensorSynchronizer,
    SyncConfig,
    decode_bgra_to_rgb,
    decode_depth_bgra,
    decode_lidar_points,
    decode_semantic_tags,
    downsample_points,
    encode_lidar_points,
    filter_points,
    make_observation,
)


# --------------------------------------------------------------------- decoding
def test_decode_bgra_to_rgb_swizzles_channels():
    raw = bytes([1, 2, 3, 255, 10, 20, 30, 255])  # two BGRA pixels
    rgb = decode_bgra_to_rgb(raw, width=2, height=1)
    assert rgb == bytes([3, 2, 1, 30, 20, 10])


def test_decode_bgra_rejects_wrong_length():
    with pytest.raises(ValueError):
        decode_bgra_to_rgb(b"\x00" * 6, width=2, height=1)


def test_decode_depth_bgra_returns_metres():
    depth_m = 12.5
    scale = 1000.0 / (256.0**3 - 1.0)
    value = int(round(depth_m / scale))
    b, g, r = value & 0xFF, (value >> 8) & 0xFF, (value >> 16) & 0xFF
    depths = decode_depth_bgra(bytes([b, g, r, 0]), width=1, height=1)
    assert depths[0] == pytest.approx(depth_m, abs=1e-3)


def test_decode_semantic_tags():
    raw = bytes([5, 6, 7, 255])
    assert decode_semantic_tags(raw, 1, 1) == [(5, 6, 7)]


def test_lidar_roundtrip_and_length_guard():
    points = [(1.0, 2.0, 3.0, 0.5), (-4.0, 5.0, 6.0, 0.9)]
    decoded = decode_lidar_points(encode_lidar_points(points))
    assert len(decoded) == 2
    for got, want in zip(decoded, points):
        assert got == pytest.approx(want)
    with pytest.raises(ValueError):
        decode_lidar_points(b"\x00" * 10)


def test_filter_and_downsample_bound_payload():
    points = [
        (0.0, 0.0, 0.0, 1.0),
        (float("nan"), 0.0, 0.0, 1.0),
        (500.0, 0.0, 0.0, 1.0),
        (1.0, 1.0, -2.0, 1.0),
        (2.0, 2.0, 0.5, 1.0),
    ]
    kept = filter_points(points, max_range_m=100.0, ground_z=0.0)
    assert (1.0, 1.0, -2.0, 1.0) not in kept  # below ground
    assert all(math.isfinite(p[0]) for p in kept)
    many = [(float(i), 0.0, 1.0, 1.0) for i in range(1000)]
    sampled = downsample_points(many, max_points=100)
    assert len(sampled) <= 100
    assert downsample_points(many, 100) == sampled  # deterministic


# ------------------------------------------------------------- synchronization
def _obs(bucket: str, frame: int, ts: float, calibration="calib_a"):
    if bucket == "camera":
        return make_observation(
            sensor_id="camera_rgb_front",
            sensor_type=SensorType.CAMERA_RGB,
            frame_id=frame,
            simulation_timestamp=ts,
            calibration_id=calibration,
            width=640,
            height=360,
        )
    return make_observation(
        sensor_id="lidar_top",
        sensor_type=SensorType.LIDAR,
        frame_id=frame,
        simulation_timestamp=ts,
        calibration_id=calibration,
        point_count=1000,
    )


def test_sync_matches_camera_and_lidar():
    sync = SensorSynchronizer(SyncConfig(timestamp_tolerance_s=0.05))
    assert sync.push(_obs("camera", 1, 1.0))["state"] == SyncState.PENDING.value
    result = sync.push(_obs("lidar", 1, 1.01))
    assert result["state"] == SyncState.SYNCED.value
    assert result["usable"] is True
    assert result["pair"]["calibration_id"] == "calib_a"
    assert sync.stats()["synced_frames"] == 1


def test_sync_reports_missing_camera_then_recovers():
    sync = SensorSynchronizer(SyncConfig(sensor_timeout_s=1.0))
    sync.push(_obs("lidar", 3, 0.0))
    events = sync.tick(2.0)
    assert any(e["missing"] == "camera" for e in events)
    assert sync.stats()["errors_by_state"]["missing_camera"] == 1
    # Recovery: a fresh matched frame synchronizes again.
    sync.push(_obs("camera", 4, 2.1))
    result = sync.push(_obs("lidar", 4, 2.1))
    assert result["state"] == SyncState.SYNCED.value


def test_sync_reports_missing_lidar():
    sync = SensorSynchronizer(SyncConfig(sensor_timeout_s=1.0))
    sync.push(_obs("camera", 2, 0.0))
    events = sync.tick(1.5)
    assert any(e["missing"] == "lidar" for e in events)


def test_sync_rejects_late_camera_frame():
    sync = SensorSynchronizer()
    sync.push(_obs("camera", 5, 0.5))
    sync.push(_obs("lidar", 5, 0.5))
    late = sync.push(_obs("camera", 4, 0.4))
    assert late["accepted"] is False
    assert late["state"] == SyncState.OUT_OF_ORDER.value


def test_sync_detects_duplicate_frame():
    sync = SensorSynchronizer()
    sync.push(_obs("lidar", 7, 0.7))
    duplicate = sync.push(_obs("lidar", 7, 0.7))
    assert duplicate["accepted"] is False
    assert duplicate["state"] == SyncState.DUPLICATE.value


def test_sync_rejects_timestamp_mismatch():
    sync = SensorSynchronizer(SyncConfig(timestamp_tolerance_s=0.05))
    sync.push(_obs("camera", 8, 1.0))
    result = sync.push(_obs("lidar", 8, 1.2))
    assert result["usable"] is False
    assert result["pair"]["usable"] is False
    assert result["state"] == SyncState.TIMESTAMP_MISMATCH.value


def test_sync_rejects_calibration_mismatch():
    sync = SensorSynchronizer()
    sync.push(_obs("camera", 9, 1.0, calibration="calib_a"))
    result = sync.push(_obs("lidar", 9, 1.0, calibration="calib_b"))
    assert result["usable"] is False
    assert result["state"] == SyncState.TIMESTAMP_MISMATCH.value


def test_sync_handles_disconnect_and_reconnect():
    sync = SensorSynchronizer()
    sync.mark_disconnected("camera")
    rejected = sync.push(_obs("camera", 1, 1.0))
    assert rejected["accepted"] is False
    assert rejected["state"] == SyncState.DISCONNECTED.value
    assert sync.health()["camera"]["state"] == "disconnected"
    sync.reconnect("camera")
    assert sync.push(_obs("camera", 2, 2.0))["accepted"] is True


def test_declared_single_sensor_session_is_not_reported_as_synced():
    sync = SensorSynchronizer(SyncConfig(require_camera=False))
    result = sync.push(_obs("lidar", 11, 1.1))

    assert result["state"] == SyncState.SINGLE_SENSOR.value
    assert result["usable"] is True
    assert result["pair"]["mode"] == "lidar_only"
    assert result["pair"]["camera"] is None
    assert sync.pending_frames() == []
    assert sync.stats()["synced_frames"] == 1


# -------------------------------------------------------------------- storage
def test_sensor_store_writes_and_reports(tmp_path):
    store = SensorStore(tmp_path, "run_test", max_bytes=10_000)
    camera = make_observation(
        sensor_id="camera_rgb_front",
        sensor_type=SensorType.CAMERA_RGB,
        frame_id=1,
        simulation_timestamp=0.1,
        source=SourceKind.CARLA_LIVE,
    )
    path = store.save_camera(camera, b"\x00" * 24)
    assert path.exists()
    lidar = make_observation(
        sensor_id="lidar_top",
        sensor_type=SensorType.LIDAR,
        frame_id=1,
        simulation_timestamp=0.1,
        point_count=2,
    )
    store.save_lidar(lidar, [(1.0, 2.0, 3.0, 0.5)])
    summary = store.summary()
    assert summary["files"] == 2
    assert summary["bytes"] > 0
    store.cleanup()
    assert not store.run_dir.exists()


def test_sensor_store_enforces_budget(tmp_path):
    store = SensorStore(tmp_path, "run_limit", max_bytes=10)
    with pytest.raises(DatasetLimitExceeded):
        store.save_camera(
            make_observation(
                sensor_id="cam",
                sensor_type=SensorType.CAMERA_RGB,
                frame_id=1,
                simulation_timestamp=0.0,
            ),
            b"\x00" * 32,
        )
