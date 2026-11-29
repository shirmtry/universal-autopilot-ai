"""HTTP + WebSocket contract tests for the V3.1 CARLA surface."""

from __future__ import annotations

from test_carla_v3_1 import _config, _install_fake_carla, _live_env

from simulation.carla.service import CarlaService


def _wire_app(app, monkeypatch, tmp_path):
    _install_fake_carla(monkeypatch)
    _live_env(monkeypatch)
    service = CarlaService(
        config=_config(),
        report_path=tmp_path / "missing-report.json",
        evidence_dir=tmp_path / "runs",
    )
    app.state.carla_v3_1 = service
    return service


def test_v3_1_status_is_honest_when_live_is_blocked(app_client):
    client, _, _ = app_client
    response = client.get("/api/v3_1/carla/status")
    assert response.status_code == 200
    body = response.json()
    assert body["version"] == "3.1.0"
    assert body["api_prefix"] == "/api/v3_1/carla"
    assert body["live_enabled"] is False
    assert body["hardware_gate"]["allowed"] is False
    assert body["connection"]["connected"] is False
    assert body["simulation_only"] is True
    assert body["real_vehicle_control"] is False
    assert body["perception"]["model_status"] == "NOT_INSTALLED"
    assert len(body["scenarios"]) == 10


def test_v3_1_live_endpoints_answer_409_when_blocked(app_client):
    client, _, _ = app_client
    for method, path, payload in (
        ("post", "/api/v3_1/carla/connect", None),
        ("post", "/api/v3_1/carla/session/start", {}),
        ("post", "/api/v3_1/carla/validation/run", {"frames": 2}),
        ("get", "/api/v3_1/carla/maps", None),
    ):
        response = (
            getattr(client, method)(path, json=payload)
            if payload is not None
            else getattr(client, method)(path)
        )
        assert response.status_code == 409, (path, response.text)
        assert response.json()["error"]["details"]["code"] == "carla_live_unavailable"


def test_v3_1_unknown_ids_return_404(app_client):
    client, _, _ = app_client
    assert client.get("/api/v3_1/carla/session/missing").status_code == 404
    assert client.get("/api/v3_1/carla/validation/missing").status_code == 404
    assert client.get("/api/v3_1/carla/evidence/missing").status_code == 404
    assert client.get("/api/v3_1/carla/scenarios/nope").status_code == 404


def test_v3_1_validation_payload_is_validated(app_client):
    client, _, _ = app_client
    response = client.post("/api/v3_1/carla/validation/run", json={"frames": 0})
    assert response.status_code == 422


def test_v3_1_scenario_endpoints(app_client):
    client, _, _ = app_client
    listing = client.get("/api/v3_1/carla/scenarios").json()["scenarios"]
    assert [item["id"] for item in listing][0] == "SCN_01_BASIC_SPAWN"
    single = client.get("/api/v3_1/carla/scenarios/SCN_05_LIDAR")
    assert single.status_code == 200
    assert single.json()["version"] == "1.0"


def test_v3_1_fixture_backed_full_flow(app_client, monkeypatch):
    client, app, tmp_path = app_client
    service = _wire_app(app, monkeypatch, tmp_path)

    connected = client.post("/api/v3_1/carla/connect")
    assert connected.status_code == 200, connected.text
    assert connected.json()["status"]["connected"] is True
    assert client.get("/api/v3_1/carla/maps").json()["maps"]
    assert client.get("/api/v3_1/carla/vehicles").json()["simulation_only"] is True

    started = client.post(
        "/api/v3_1/carla/session/start",
        json={"spawn_index": 1, "control_mode": "PROJECT_AI"},
    )
    assert started.status_code == 200, started.text
    session_id = started.json()["session_id"]
    assert started.json()["state"] == "RUNNING"

    snapshot = client.get(f"/api/v3_1/carla/session/{session_id}").json()
    assert snapshot["vehicle"]["role_name"] == "hero"
    assert (
        len(client.get(f"/api/v3_1/carla/sensors?session_id={session_id}").json()["sensors"]) == 2
    )
    sensor_id = client.get(f"/api/v3_1/carla/sensors?session_id={session_id}").json()["sensors"][0][
        "sensor_id"
    ]
    assert (
        client.get(
            f"/api/v3_1/carla/sensors/{sensor_id}/status?session_id={session_id}"
        ).status_code
        == 200
    )
    assert client.get(f"/api/v3_1/carla/camera/latest?session_id={session_id}").status_code == 409

    service.get_session(session_id).tick()
    camera = client.get(f"/api/v3_1/carla/camera/latest?session_id={session_id}")
    assert camera.status_code == 200
    assert camera.json()["data_source"] == "carla_live"
    lidar = client.get(f"/api/v3_1/carla/lidar/latest?session_id={session_id}")
    assert lidar.status_code == 200
    assert lidar.json()["label"] == "CARLA SIMULATED LIDAR MEASUREMENT"
    sync = client.get(f"/api/v3_1/carla/synchronization/status?session_id={session_id}").json()
    assert sync["latest"]["synchronization_status"] == "COMPLETE"

    paused = client.post(f"/api/v3_1/carla/session/{session_id}/pause")
    assert paused.status_code == 200 and paused.json()["state"] == "PAUSED"
    resumed = client.post(f"/api/v3_1/carla/session/{session_id}/resume")
    assert resumed.status_code == 200 and resumed.json()["state"] == "RUNNING"

    with client.websocket_connect(f"/ws/v3_1/carla/session/{session_id}") as websocket:
        bootstrap = websocket.receive_json()
        assert bootstrap["type"] == "v3_1_session"
        assert bootstrap["data"]["session_id"] == session_id
        websocket.send_text("next")
        frame = websocket.receive_json()
        assert frame["data"]["frames_recorded"] >= 1

    run = client.post(
        "/api/v3_1/carla/validation/run",
        json={"frames": 2, "profile": "LOW", "map": "Town01"},
    )
    assert run.status_code == 200, run.text
    body = run.json()
    assert body["frames_collected"] == 2
    assert body["report"]["status"] == "PASS"
    assert body["evidence"]["verification"]["valid"] is True
    evidence = client.get(f"/api/v3_1/carla/evidence/{body['run_id']}")
    assert evidence.status_code == 200
    assert evidence.json()["verification"]["valid"] is True
    assert client.get(f"/api/v3_1/carla/validation/{body['run_id']}").status_code == 200
    assert client.get("/api/v3_1/carla/runs").json()["runs"][0]["run_id"] == body["run_id"]

    stopped = client.post(f"/api/v3_1/carla/session/{session_id}/stop")
    assert stopped.status_code == 200
    assert stopped.json()["state"] == "STOPPED"
    assert client.post("/api/v3_1/carla/disconnect").status_code == 200


def test_v3_1_vehicle_spawn_and_destroy_endpoints(app_client, monkeypatch):
    client, app, tmp_path = app_client
    _wire_app(app, monkeypatch, tmp_path)
    client.post("/api/v3_1/carla/connect")
    started = client.post("/api/v3_1/carla/session/start", json={"spawn_ego": False}).json()
    session_id = started["session_id"]
    assert started["vehicle"] is None

    spawned = client.post(
        "/api/v3_1/carla/vehicle/spawn",
        json={"session_id": session_id, "spawn_index": 2},
    )
    assert spawned.status_code == 200, spawned.text
    assert spawned.json()["vehicle"]["spawn_index"] == 2
    assert len(spawned.json()["sensors"]) == 2

    destroyed = client.post("/api/v3_1/carla/vehicle/destroy", json={"session_id": session_id})
    assert destroyed.status_code == 200
    assert destroyed.json()["vehicle"] is None
    client.post(f"/api/v3_1/carla/session/{session_id}/stop")
