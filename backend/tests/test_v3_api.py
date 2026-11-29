"""HTTP + WebSocket contract tests for the V3 surface."""

from __future__ import annotations

import time
from pathlib import Path


def _start(client, **overrides):
    payload = {
        "scenario_id": "scn_emergency_stop",
        "real_time": False,
        "time_limit": 5.0,
        "dt": 0.1,
        "seed": 7,
    }
    payload.update(overrides)
    response = client.post("/api/v3/sessions/start", json=payload)
    assert response.status_code == 200, response.text
    return response.json()


def _wait_terminal(client, session_id: str, timeout: float = 20.0) -> dict:
    deadline = time.time() + timeout
    latest = {}
    while time.time() < deadline:
        latest = client.get(f"/api/v3/sessions/{session_id}").json()
        if latest.get("status") in ("completed", "stopped", "failed"):
            return latest
        time.sleep(0.05)
    raise AssertionError(f"V3 session did not finish: {latest}")


def test_v3_status_is_honest_about_capabilities(app_client):
    client, _, _ = app_client
    response = client.get("/api/v3/status")
    assert response.status_code == 200
    body = response.json()

    assert body["version"] == "3.0.0"
    assert body["source"] == "local_simulation"
    assert body["sensor_mode"] == "lidar_only"
    assert body["capabilities"]["local_simulator"]["available"] is True
    assert body["capabilities"]["camera_ingestion"]["available"] is False
    assert body["capabilities"]["carla"]["real_vehicle_control"] is False
    assert body["capabilities"]["carla"]["support_status"] == "BLOCKED_BY_HARDWARE"
    assert "real vehicle" in body["safety_boundary"]

    statuses = {model["id"]: model["status"] for model in body["models"]}
    assert statuses["lidar_clustering_baseline"] == "DEMONSTRATION"
    assert statuses["camera_detector"] == "NOT_INSTALLED"
    assert statuses["carla_v3_adapter"] == "BLOCKED_BY_HARDWARE"


def test_v3_scenario_library_groups_sensors_perception_and_safety(app_client):
    client, _, _ = app_client
    response = client.get("/api/v3/scenarios")
    assert response.status_code == 200
    body = response.json()

    assert body["sensor_mode"] == "lidar_only"
    assert body["source"] == "local_simulation"
    assert body["counts"]["total"] >= 20
    assert body["counts"]["total"] == len(body["scenarios"])

    all_ids = {scenario["scenario_id"] for scenario in body["scenarios"]}
    assert {"scn_emergency_stop", "scn_dense_traffic", "scn_four_way"} <= all_ids

    groups = body["groups"]
    assert {"v2_baseline", "v3_sensor", "v3_perception", "v3_safety"} <= set(groups)
    assert "scn_v3_lidar_dropout" in groups["v3_sensor"]
    assert "scn_v3_multi_actor_tracking" in groups["v3_perception"]
    assert "scn_v3_occluded_crossing" in groups["v3_safety"]

    partitioned = [scenario_id for ids in groups.values() for scenario_id in ids]
    assert sorted(partitioned) == sorted(all_ids)


def test_v3_session_runs_pipeline_and_writes_verifiable_evidence(app_client):
    client, _, tmp_path = app_client
    started = _start(client)
    session_id = started["session_id"]
    assert started["sensor_mode"] == "lidar_only"

    final = _wait_terminal(client, session_id)
    assert final["status"] in ("completed", "stopped")
    assert final["frames_processed"] > 0
    assert final["sensor_health"]["camera"]["available"] is False
    assert isinstance(final["safety"]["emergency_active"], bool)

    frame = client.get(f"/api/v3/sessions/{session_id}/frame").json()
    assert frame["source"] == "local_simulation"
    assert frame["sync"]["state"] == "single_sensor"
    assert frame["lidar"]["source"] == "local_simulation"
    assert frame["lidar"]["points"]
    assert frame["camera"]["available"] is False
    assert frame["ground_truth"]["available"] is True
    assert all(obj["status"] == "lidar_only" for obj in frame["fusion"]["objects"])

    sensors = client.get(f"/api/v3/sessions/{session_id}/sensors").json()
    assert sensors["sensor_mode"] == "lidar_only"
    assert sensors["camera"]["model_status"] == "NOT_INSTALLED"

    telemetry = client.get(f"/api/v3/sessions/{session_id}/telemetry").json()
    assert telemetry["ego"]
    assert "evaluation" in telemetry

    fusion = client.get(f"/api/v3/sessions/{session_id}/fusion").json()
    assert fusion["fusion"]["source"] == "local_simulation"

    safety = client.get(f"/api/v3/sessions/{session_id}/safety").json()
    assert isinstance(safety["emergency_active"], bool)

    evidence = client.get(f"/api/v3/sessions/{session_id}/evidence").json()
    assert evidence["verification"]["valid"] is True
    files = {Path(path).name for path in evidence["files"]}
    assert {"evidence.json", "metrics.json", "metrics.csv", "events.csv"} <= files

    run_id = final["run_id"]
    verified = client.get(f"/api/v3/evidence/{run_id}").json()
    assert verified["valid"] is True
    assert verified["errors"] == []

    reports = tmp_path / "reports" / "v3" / run_id
    assert (reports / "manifest.json").is_file()
    sensor_summary = (reports / "sensor_summary.json").read_text()
    assert "not a CARLA sensor capture" in sensor_summary


def test_v3_pause_resume_stop_controls(app_client):
    client, _, _ = app_client
    started = _start(client, real_time=True, time_limit=15.0, dt=0.05)
    session_id = started["session_id"]

    paused = client.post(f"/api/v3/sessions/{session_id}/pause")
    assert paused.status_code == 200
    assert paused.json()["status"] == "paused"

    resumed = client.post(f"/api/v3/sessions/{session_id}/resume")
    assert resumed.status_code == 200
    assert resumed.json()["status"] == "running"

    stopped = client.post(f"/api/v3/sessions/{session_id}/stop")
    assert stopped.status_code == 200
    assert stopped.json()["status"] == "stopped"
    assert stopped.json()["finished_at"]

    evidence = client.get(f"/api/v3/sessions/{session_id}/evidence").json()
    assert evidence["verification"]["valid"] is True


def _wait_for_channel_message(websocket, message_type: str, limit: int = 60) -> dict:
    # The stream first replays the session bootstrap snapshot when no frame exists yet.
    for _ in range(limit):
        payload = websocket.receive_json()
        if payload.get("type") == message_type:
            return payload
    raise AssertionError(f"no {message_type} message within {limit} frames")


def test_v3_session_scoped_websocket_receives_sensor_payload(app_client):
    client, _, _ = app_client
    started = _start(client, time_limit=10.0)
    session_id = started["session_id"]

    with client.websocket_connect(f"/ws/v3/sensors/{session_id}") as websocket:
        payload = _wait_for_channel_message(websocket, "v3_sensors")

    assert payload["type"] == "v3_sensors"
    assert payload["session_id"] == session_id
    assert payload["sensor_mode"] == "lidar_only"
    client.post(f"/api/v3/sessions/{session_id}/stop")


def test_v3_session_scoped_websockets_cover_every_channel(app_client):
    client, _, _ = app_client
    started = _start(client, time_limit=10.0)
    session_id = started["session_id"]
    channels = {
        "simulation": "v3_simulation",
        "sensors": "v3_sensors",
        "telemetry": "v3_telemetry",
    }

    for channel, message_type in channels.items():
        with client.websocket_connect(f"/ws/v3/{channel}/{session_id}") as websocket:
            payload = _wait_for_channel_message(websocket, message_type)
        assert payload["type"] == message_type
        assert payload["session_id"] == session_id

    client.post(f"/api/v3/sessions/{session_id}/stop")


def test_v3_unknown_session_is_not_found(app_client):
    client, _, _ = app_client
    assert client.get("/api/v3/sessions/v3sim_missing").status_code == 404
    assert client.get("/api/v3/evidence/v3run_missing").status_code == 404


def test_v3_multi_seed_benchmark_report(app_client):
    client, _, tmp_path = app_client
    response = client.post(
        "/api/v3/benchmarks/run",
        json={
            "scenario_ids": ["scn_emergency_stop"],
            "seeds": 2,
            "seed_start": 11,
            "name": "v3 test benchmark",
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()

    assert body["schema"] == "V3_BENCHMARK"
    assert body["overall"]["runs"] == 2
    assert body["overall"]["scenarios"] == 1
    assert body["scenarios"][0]["scenario_id"] == "scn_emergency_stop"
    assert len(body["scenarios"][0]["seeds"]) == 2
    assert {result["seed"] for result in body["scenarios"][0]["seeds"]} == {11, 12}
    assert body["config"]["source"] == "local_simulation"
    assert any("not a CARLA" in note for note in body["limitations"])
    assert (tmp_path / "reports" / "v3_benchmarks" / f"{body['benchmark_id']}.json").is_file()

    listed = client.get("/api/v3/benchmarks").json()["benchmarks"]
    assert any(item["benchmark_id"] == body["benchmark_id"] for item in listed)

    fetched = client.get(f"/api/v3/benchmarks/{body['benchmark_id']}").json()
    assert fetched["overall"]["runs"] == 2
