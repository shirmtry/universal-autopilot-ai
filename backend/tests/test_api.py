"""HTTP API contract tests against the real FastAPI app and SQLite store."""

from __future__ import annotations

import copy

from simulation.local_simulator.profiles import load_profile


def test_health_reports_ready_database_and_safety_boundary(app_client):
    client, _, _ = app_client
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["database"] == "ok"
    assert body["simulation_status"] == "idle"
    assert "real vehicle" in body["safety_boundary"]


def test_system_status_and_simulator_inventory(app_client):
    client, _, _ = app_client
    status = client.get("/api/system/status")
    assert status.status_code == 200
    body = status.json()
    assert body["backend"]["status"] == "ok"
    assert body["database"]["status"] == "ok"
    assert body["counts"]["scenarios"] >= 20
    assert body["counts"]["vehicle_profiles"] == 10

    simulators = client.get("/api/simulators").json()
    ids = {item["id"] for item in simulators}
    assert {"local", "carla", "sumo", "ros2"} <= ids
    local = next(item for item in simulators if item["id"] == "local")
    assert local["available"] is True


def test_map_library_and_world_geometry(app_client):
    client, _, _ = app_client
    maps = client.get("/api/maps").json()
    assert len(maps) >= 6
    assert all(item["lane_count"] > 0 for item in maps)

    world = client.get("/api/simulator/world", params={"map_id": "four_way_lights"})
    assert world.status_code == 200
    geometry = world.json()
    assert geometry["id"] == "four_way_lights"
    assert geometry["lanes"]
    assert geometry["traffic_lights"]


def test_vehicle_crud_lifecycle(app_client):
    client, _, _ = app_client
    profiles = client.get("/api/vehicles").json()
    assert len(profiles) == 10
    assert all(profile["simulated"] is True for profile in profiles)

    payload = copy.deepcopy(load_profile("veh_sedan").to_dict())
    payload["id"] = "veh_test_lab"
    payload["name"] = "Test Lab Vehicle"
    created = client.post("/api/vehicles", json=payload)
    assert created.status_code == 201
    assert created.json()["id"] == "veh_test_lab"
    assert created.json()["simulated"] is True

    fetched = client.get("/api/vehicles/veh_test_lab")
    assert fetched.status_code == 200
    assert fetched.json()["name"] == "Test Lab Vehicle"

    payload["name"] = "Renamed Lab Vehicle"
    updated = client.put("/api/vehicles/veh_test_lab", json=payload)
    assert updated.status_code == 200
    assert updated.json()["name"] == "Renamed Lab Vehicle"

    deleted = client.delete("/api/vehicles/veh_test_lab")
    assert deleted.status_code == 204
    assert client.get("/api/vehicles/veh_test_lab").status_code == 404


def test_scenario_library_and_spec(app_client):
    client, _, _ = app_client
    scenarios = client.get("/api/scenarios").json()
    assert len(scenarios) >= 20
    ids = {scenario["scenario_id"] for scenario in scenarios}
    assert {"scn_emergency_stop", "scn_dense_traffic", "scn_four_way"} <= ids
    assert all(scenario["scenario_id"] for scenario in scenarios)

    detail = client.get("/api/scenarios/scn_emergency_stop")
    assert detail.status_code == 200
    spec = detail.json()
    assert spec["scenario_id"] == "scn_emergency_stop"
    assert spec["expected_safety_properties"]


def test_unknown_resources_return_structured_error_envelopes(app_client):
    client, _, _ = app_client
    missing_scenario = client.get("/api/scenarios/does_not_exist")
    assert missing_scenario.status_code == 404
    assert missing_scenario.json()["error"]["code"] == "not_found"

    missing_run = client.get("/api/runs/run_missing")
    assert missing_run.status_code == 404
    assert missing_run.json()["error"]["code"] == "not_found"


def test_invalid_payloads_are_rejected_with_validation_envelope(app_client):
    client, _, _ = app_client
    response = client.post("/api/scenarios", json={"scenario_id": "x"})
    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "validation_error"
    assert body["error"]["details"]


def test_models_and_metric_definitions(app_client):
    client, _, _ = app_client
    models = client.get("/api/models").json()
    assert any(model["id"] == "model_stack_baseline_v1" for model in models)
    assert all("simulated" not in model or model.get("simulated") is not False for model in models)

    definitions = client.get("/api/metrics/definitions").json()
    names = {item["name"] for item in definitions}
    assert {"collision_count", "route_completion_pct", "lane_violation_count"} <= names
    for item in definitions:
        assert item["formula"]
        assert item["unit"]
        assert item["validity"]


def test_settings_read_and_update(app_client):
    client, _, _ = app_client
    settings = client.get("/api/settings").json()["settings"]
    assert settings["default_simulator"]["value"] == "local"

    response = client.put(
        "/api/settings",
        json={
            "default_language": "vi",
            "simulation": {"tick_hz": 10, "dt": 0.1, "real_time_live": True},
        },
    )
    assert response.status_code == 200
    updated = response.json()["settings"]
    assert updated["default_language"]["value"] == "vi"
    assert updated["simulation"]["value"]["tick_hz"] == 10


def test_analytics_overview_has_required_aggregates(app_client):
    client, _, _ = app_client
    body = client.get("/api/analytics/overview").json()
    assert "totals" in body
    assert "averages" in body
    assert "safety" in body
    assert "per_scenario" in body
    assert body["totals"]["runs"] == 0
