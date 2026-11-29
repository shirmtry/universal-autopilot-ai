"""Tests for the shared V3 LiDAR-only perception pipeline."""

from __future__ import annotations

from backend.app.v3.contracts import SourceKind, SyncState
from backend.app.v3.pipeline import (
    MAX_STREAM_POINTS,
    V3PerceptionPipeline,
    ground_truth_positions,
    synthesize_lidar_points,
)


def _frame(actors=None):
    return {
        "sim_time": 1.5,
        "tick": 3,
        "ego": {"x": 0.0, "y": 0.0, "heading": 0.0, "speed_mps": 8.0},
        "actors": actors
        if actors is not None
        else [
            {
                "id": "veh_1",
                "kind": "vehicle",
                "x": 10.0,
                "y": 0.0,
                "heading": 0.0,
                "length": 4.5,
                "width": 1.9,
            },
            {
                "id": "ped_1",
                "kind": "pedestrian",
                "x": 5.0,
                "y": 3.0,
                "heading": 0.0,
                "length": 0.5,
                "width": 0.5,
            },
        ],
    }


def test_synthetic_lidar_includes_ground_and_actor_returns():
    frame = _frame()
    points = synthesize_lidar_points(frame["ego"], frame["actors"])
    ground = [point for point in points if point[2] < -1.5]
    above = [point for point in points if point[2] > -1.5]

    assert len(ground) == 90
    assert len(above) >= 30
    assert all(point[3] >= 0.0 for point in points)


def test_ego_frame_truth_positions():
    truth = ground_truth_positions(_frame()["ego"], _frame()["actors"])
    assert truth[0] == (10.0, 0.0)
    assert truth[1] == (5.0, 3.0)


def test_pipeline_clusters_vehicle_and_pedestrian_and_reports_single_sensor():
    pipeline = V3PerceptionPipeline()
    result = pipeline.process(_frame(), frame_id=1, dt=0.1)

    assert result["sync"]["state"] == SyncState.SINGLE_SENSOR.value
    assert result["sync"]["pair"]["mode"] == "lidar_only"
    labels = {cluster["label"] for cluster in result["clusters"]}
    assert "vehicle" in labels
    assert len(result["stream_points"]) <= MAX_STREAM_POINTS
    assert result["camera"]["available"] is False
    assert result["camera"]["model_status"] == "NOT_INSTALLED"


def test_pipeline_never_claims_fusion_without_camera():
    pipeline = V3PerceptionPipeline()
    result = pipeline.process(_frame(), frame_id=2, dt=0.1)

    assert result["fusion"]["status_counts"]["fused"] == 0
    assert result["fusion"]["status_counts"]["camera_only"] == 0
    assert result["fusion"]["status_counts"]["lidar_only"] == len(result["clusters"])
    assert all(obj["status"] == "lidar_only" for obj in result["fusion"]["objects"])
    assert result["fusion"]["source"] == SourceKind.LOCAL_SIMULATION.value


def test_pipeline_evaluates_against_truth_for_diagnostics_only():
    pipeline = V3PerceptionPipeline()
    result = pipeline.process(_frame(), frame_id=3, dt=0.1)
    evaluation = result["evaluation"]

    assert evaluation["truth_count"] == 2
    assert evaluation["matched"] >= 1
    assert "evaluation only" in evaluation["note"].lower()


def test_empty_scene_reports_no_objects():
    pipeline = V3PerceptionPipeline()
    result = pipeline.process(_frame(actors=[]), frame_id=4, dt=0.1)

    assert result["clusters"] == []
    assert result["fusion"]["objects"] == []
    assert result["evaluation"]["truth_count"] == 0


def test_lidar_dropout_is_reported_and_recovers():
    pipeline = V3PerceptionPipeline()
    pipeline.process(_frame(), frame_id=5, dt=0.1)

    dropped = _frame()
    dropped["sensor_health"] = {"lidar": {"enabled": True, "healthy": False}}
    result = pipeline.process(dropped, frame_id=6, dt=0.1)

    assert result["sync"]["state"] == "missing_lidar"
    assert result["sync"]["usable"] is False
    assert result["points"] == []
    assert result["clusters"] == []
    assert result["sensor_health"]["lidar"]["healthy"] is False

    recovered = pipeline.process(_frame(), frame_id=7, dt=0.1)
    assert recovered["sync"]["state"] == SyncState.SINGLE_SENSOR.value
    assert recovered["sensor_health"]["lidar"]["healthy"] is True
