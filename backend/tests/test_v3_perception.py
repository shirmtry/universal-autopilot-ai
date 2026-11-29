"""Tests for V3 clustering, tracking and camera-LiDAR fusion."""

from __future__ import annotations

import math

import pytest

from backend.app.v3.contracts import (
    CameraIntrinsics,
    Cluster3D,
    Detection2D,
    FusionStatus,
    SensorType,
)
from backend.app.v3.perception import (
    CameraPerception,
    LidarPerception,
    ObjectTracker,
    cluster_points,
    evaluate_against_truth,
    fuse_objects,
    label_cluster,
    project_point,
)
from backend.app.v3.sensors import make_observation


def _box_points(cx, cy, cz, n=12, spread=1.0):
    points = []
    for i in range(n):
        angle = (2 * math.pi * i) / n
        points.append((cx + spread * math.cos(angle), cy + spread * math.sin(angle), cz, 0.5))
    return points


def _cluster(cid, x, y, z=0.5, extent=(4.0, 2.0, 1.5)):
    return Cluster3D(
        cluster_id=cid,
        label="vehicle",
        x=x,
        y=y,
        z=z,
        extent=extent,
        point_count=20,
        confidence=0.8,
        sensor_id="lidar_top",
        frame_id=1,
    )


def _detection(did, bbox, confidence=0.9):
    return Detection2D(
        detection_id=did,
        label="vehicle",
        confidence=confidence,
        bbox=bbox,
        sensor_id="camera_rgb_front",
        frame_id=1,
    )


# ------------------------------------------------------------------ clustering
def test_cluster_points_separates_distant_objects():
    points = _box_points(5.0, 0.0, 0.5) + _box_points(5.0, 8.0, 0.5)
    clusters = cluster_points(points, cell_size=1.5, min_points=3)
    assert len(clusters) == 2
    assert all(c["count"] >= 3 for c in clusters)


def test_cluster_points_drops_sparse_noise():
    points = [(0.0, 0.0, 0.5, 0.5), (0.2, 0.1, 0.5, 0.5)]  # only 2 points
    assert cluster_points(points, cell_size=1.5, min_points=3) == []


def test_label_cluster_heuristics():
    assert label_cluster((4.5, 2.0, 1.5), 50)[0] == "vehicle"
    assert label_cluster((0.6, 0.6, 1.7), 10)[0] == "pedestrian"
    assert label_cluster((30.0, 30.0, 10.0), 5)[0] == "unknown"


def test_lidar_perception_is_labelled_demonstration():
    perception = LidarPerception()
    describe = perception.describe()
    assert describe["model_status"] == "DEMONSTRATION"
    assert describe["trained"] is False
    assert describe["uses_ground_truth"] is False
    obs = make_observation(
        sensor_id="lidar_top",
        sensor_type=SensorType.LIDAR,
        frame_id=3,
        simulation_timestamp=0.3,
        point_count=24,
    )
    detections = perception.detect(obs, _box_points(5, 0, 0.5) + _box_points(5, 8, 0.5))
    assert len(detections) == 2
    assert all(d.frame_id == 3 for d in detections)


def test_camera_perception_reports_not_installed():
    perception = CameraPerception()
    assert perception.describe()["model_status"] == "NOT_INSTALLED"
    assert perception.detect("anything") == []


# -------------------------------------------------------------------- tracking
def test_tracker_preserves_identity_across_frames():
    tracker = ObjectTracker(gate_distance_m=3.0, velocity_alpha=1.0)
    first = tracker.update([_cluster("a", 10.0, 0.0)], dt=0.1)
    assert len(first) == 1
    track_id = first[0].track_id
    second = tracker.update([_cluster("b", 10.5, 0.0)], dt=0.1)
    assert second[0].track_id == track_id
    assert second[0].speed_mps == pytest.approx(5.0, abs=1.0)


def test_tracker_tolerates_missing_detection():
    tracker = ObjectTracker(gate_distance_m=3.0, max_misses=3)
    tracker.update([_cluster("a", 10.0, 0.0)], dt=0.1)
    coasted = tracker.update([], dt=0.1)
    assert len(coasted) == 1
    assert coasted[0].misses == 1


def test_tracker_expires_after_max_misses():
    tracker = ObjectTracker(gate_distance_m=3.0, max_misses=1)
    tracker.update([_cluster("a", 10.0, 0.0)], dt=0.1)
    tracker.update([], dt=0.1)
    expired = tracker.update([], dt=0.1)
    assert expired == []


# ---------------------------------------------------------------------- fusion
def _intrinsics():
    return CameraIntrinsics.from_fov(640, 360, 90.0)


def test_project_point_center_and_behind_camera():
    projection = project_point((10.0, 0.0, 0.0), _intrinsics())
    assert projection.in_image is True
    assert projection.u == pytest.approx(320.0)
    assert projection.v == pytest.approx(180.0)
    assert projection.depth_m == pytest.approx(10.0)
    behind = project_point((-5.0, 0.0, 0.0), _intrinsics())
    assert behind.in_image is False


def test_fusion_labels_single_sensor_separately():
    clusters = [_cluster("c1", 10.0, 0.0), _cluster("c2", 10.0, 4.0)]
    detections = [_detection("d1", (300, 160, 340, 200)), _detection("d2", (40, 40, 90, 90))]
    result = fuse_objects(
        frame_id=1,
        clusters=clusters,
        detections=detections,
        intrinsics=_intrinsics(),
        calibration_id="calib_a",
    )
    assert result["status_counts"]["fused"] == 1
    assert result["status_counts"]["lidar_only"] == 1
    assert result["status_counts"]["camera_only"] == 1
    fused = next(o for o in result["objects"] if o["status"] == FusionStatus.FUSED.value)
    assert fused["sensors"] == ["camera", "lidar"]
    assert fused["provenance"]["camera_detection_id"] == "d1"
    assert fused["provenance"]["lidar_cluster_id"] == "c1"
    camera_only = next(
        o for o in result["objects"] if o["status"] == FusionStatus.CAMERA_ONLY.value
    )
    assert camera_only["x"] is None
    assert camera_only["provenance"]["position_available"] is False


def test_fusion_with_lidar_only_never_claims_fused():
    result = fuse_objects(
        frame_id=2,
        clusters=[_cluster("c1", 10.0, 0.0)],
        detections=[],
        intrinsics=_intrinsics(),
        calibration_id="calib_a",
    )
    assert result["status_counts"]["fused"] == 0
    assert result["status_counts"]["lidar_only"] == 1
    assert result["sensors_used"] == ["lidar"]


def test_fusion_with_camera_only_has_no_position():
    result = fuse_objects(
        frame_id=3,
        clusters=[],
        detections=[_detection("d1", (100, 100, 140, 140))],
        intrinsics=_intrinsics(),
        calibration_id="calib_a",
    )
    assert result["status_counts"]["camera_only"] == 1
    obj = result["objects"][0]
    assert obj["status"] == FusionStatus.CAMERA_ONLY.value
    assert obj["x"] is None


def test_evaluate_against_truth_reports_position_error():
    objects = [
        {"x": 10.0, "y": 0.0},
        {"x": 10.0, "y": 4.0},
    ]
    metrics = evaluate_against_truth(objects, [(10.0, 0.0), (10.0, 4.0), (50.0, 50.0)])
    assert metrics["matched"] == 2
    assert metrics["precision"] == 1.0
    assert metrics["recall"] == pytest.approx(2 / 3, abs=1e-3)
    assert metrics["mean_error_m"] == 0.0
