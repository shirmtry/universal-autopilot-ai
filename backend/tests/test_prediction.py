"""Trajectory prediction: ego future, uncertainty growth and conflict scoring."""

from __future__ import annotations

import pytest

from backend.app.prediction.engine import TrajectoryPredictor
from simulation.local_simulator.maps import build_route, load_map


@pytest.fixture(scope="module")
def route():
    map_data = load_map("straight_road")
    return build_route(map_data, ["sr_eb"])


def track(x: float, y: float, vx: float = 0.0, kind: str = "vehicle") -> dict:
    return {
        "track_id": "trk_1",
        "kind": kind,
        "x": x,
        "y": y,
        "vx": vx,
        "vy": 0.0,
        "heading": 0.0,
        "speed_mps": abs(vx),
        "length": 4.5,
        "width": 1.8,
    }


def test_prediction_produces_horizon_and_ego_future(route):
    predictor = TrajectoryPredictor(horizon_s=2.0, step_s=0.5)
    ego = {"speed_mps": 10.0, "route_s": 0.0}
    result = predictor.predict([track(40.0, 0.0)], ego, route, {"visibility": 1.0})
    assert result["method"] == "constant_velocity"
    assert [point["t"] for point in result["ego_future"]] == [0.5, 1.0, 1.5, 2.0]
    assert result["ego_future"][0]["x"] == pytest.approx(-15.0)  # route starts at x=-20
    assert len(result["predictions"][0]["points"]) == 4


def test_uncertainty_grows_with_horizon_and_low_visibility(route):
    predictor = TrajectoryPredictor()
    result = predictor.predict(
        [track(40.0, 0.0)], {"speed_mps": 8.0, "route_s": 0.0}, route, {"visibility": 0.2}
    )
    points = result["predictions"][0]["points"]
    assert points[-1]["uncertainty_m"] > points[0]["uncertainty_m"]
    clear = predictor.predict(
        [track(40.0, 0.0)], {"speed_mps": 8.0, "route_s": 0.0}, route, {"visibility": 1.0}
    )
    assert points[-1]["uncertainty_m"] > clear["predictions"][0]["points"][-1]["uncertainty_m"]


def test_stationary_vehicle_ahead_is_a_conflict(route):
    predictor = TrajectoryPredictor()
    ego = {"speed_mps": 10.0, "route_s": 0.0}
    result = predictor.predict([track(-14.0, -3.5, vx=0.0)], ego, route, {"visibility": 1.0})
    assert result["conflicts"], "a stopped vehicle directly ahead must be flagged"
    assert result["conflicts"][0]["min_distance_m"] < 2.5
    assert result["max_risk"] > 0.0


def test_offscreen_track_is_not_a_conflict(route):
    predictor = TrajectoryPredictor()
    ego = {"speed_mps": 10.0, "route_s": 0.0}
    result = predictor.predict([track(50.0, 50.0)], ego, route, {"visibility": 1.0})
    assert result["predictions"]
    assert result["conflicts"] == []
