"""End-to-end workflows through the API: evidence packages, exports and live control."""

from __future__ import annotations

import json
import time


def _run_scenario(client, scenario_id: str = "scn_urban_straight", **overrides):
    payload = {"time_limit": 12.0, "seed": 4242}
    payload.update(overrides)
    response = client.post(f"/api/scenarios/{scenario_id}/run", json=payload)
    assert response.status_code == 200, response.text
    return response.json()


def test_headless_run_produces_evidence_and_exports(app_client):
    client, app, tmp_path = app_client
    result = _run_scenario(client)
    run_id = result["run_id"]
    assert run_id.startswith("run_")
    assert result["metrics"]["collision_count"] == 0
    assert result["evidence"]["files"]

    evidence_dir = tmp_path / "reports" / run_id
    for filename in ("evidence.json", "metrics.csv", "events.csv"):
        assert (evidence_dir / filename).exists(), f"missing evidence file {filename}"

    evidence = json.loads((evidence_dir / "evidence.json").read_text(encoding="utf-8"))
    assert evidence["run"]["run_id"] == run_id
    assert evidence["scenario"]["scenario_id"] == "scn_urban_straight"
    assert "Simulation-only" in evidence["safety_boundary"] or "simulation-only" in (
        evidence["safety_boundary"].lower()
    )

    detail = client.get(f"/api/runs/{run_id}")
    assert detail.status_code == 200
    assert detail.json()["status"] == "completed"

    metrics = client.get(f"/api/runs/{run_id}/metrics")
    assert metrics.status_code == 200
    body = metrics.json()
    assert body["metrics"]
    assert body["metric_definitions"]
    assert all(definition["formula"] for definition in body["metric_definitions"])

    events = client.get(f"/api/runs/{run_id}/events")
    assert events.status_code == 200
    assert "events" in events.json() and "safety_events" in events.json()


def test_json_and_csv_exports_are_consistent(app_client):
    client, _, _ = app_client
    run_id = _run_scenario(client, time_limit=8.0)["run_id"]

    exported_json = client.get(f"/api/runs/{run_id}/export", params={"format": "json"})
    assert exported_json.status_code == 200
    assert exported_json.headers["content-type"].startswith("application/json")
    assert json.loads(exported_json.content)["run"]["run_id"] == run_id

    metrics_csv = client.get(
        f"/api/runs/{run_id}/export", params={"format": "csv", "kind": "metrics"}
    )
    assert metrics_csv.status_code == 200
    header = metrics_csv.text.splitlines()[0]
    assert "name" in header and "value" in header and "unit" in header

    events_csv = client.get(
        f"/api/runs/{run_id}/export", params={"format": "csv", "kind": "events"}
    )
    assert events_csv.status_code == 200
    assert events_csv.text.splitlines()[0]


def test_reproducibility_verification_matches_telemetry_hash(app_client):
    client, _, _ = app_client
    run_id = _run_scenario(client, time_limit=8.0)["run_id"]

    response = client.post(f"/api/runs/{run_id}/verify-reproducibility")
    assert response.status_code == 200
    body = response.json()
    assert body["reproducible"] is True
    assert body["original_hash"] == body["repeat_hash"]

    updated = client.get(f"/api/runs/{run_id}/metrics").json()
    verified = next(
        metric for metric in updated["metrics"] if metric["name"] == "reproducibility_verified"
    )
    assert verified["value"] == 1.0


def test_reports_listing_includes_generated_evidence(app_client):
    client, _, _ = app_client
    run_id = _run_scenario(client, time_limit=8.0)["run_id"]
    reports = client.get("/api/reports").json()
    assert any(report["run_id"] == run_id for report in reports)


def test_batch_runner_executes_each_requested_combination(app_client):
    client, _, _ = app_client
    response = client.post(
        "/api/scenarios/batch-run",
        json={
            "scenario_ids": ["scn_urban_straight", "scn_static_obstacle"],
            "repeats": 2,
            "seed_start": 500,
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["requested"] == 4
    assert body["executed"] == 4
    seeds = [item["seed"] for item in body["results"]]
    assert seeds == [500, 501, 500, 501]
    assert all(item["run_id"].startswith("run_") for item in body["results"])


def test_live_session_control_requires_and_tracks_session_id(app_client):
    client, _, _ = app_client
    started = client.post(
        "/api/simulator/start",
        json={
            "scenario_id": "scn_urban_straight",
            "real_time": False,
            "time_limit": 40.0,
            "seed": 11,
        },
    )
    assert started.status_code == 200, started.text
    session = started.json()
    session_id = session["session_id"]
    assert session["status"] == "running"

    deadline = time.time() + 8.0
    while time.time() < deadline:
        status = client.get("/api/simulator/status").json()
        if status["sim_time"] >= 0.3:
            break
        time.sleep(0.05)
    assert status["sim_time"] > 0.0

    try:
        unknown = client.post("/api/simulator/pause", json={"session_id": "sim_unknown"})
        assert unknown.status_code == 404
        assert unknown.json()["error"]["code"] == "not_found"

        paused = client.post("/api/simulator/pause", json={"session_id": session_id})
        assert paused.status_code == 200
        assert paused.json()["status"] == "paused"

        resumed = client.post("/api/simulator/resume", json={"session_id": session_id})
        assert resumed.status_code == 200
        assert resumed.json()["status"] == "running"
    finally:
        stopped = client.post("/api/simulator/stop", json={"session_id": session_id})
    assert stopped.status_code == 200
    assert stopped.json()["status"] in ("stopped", "completed")
    assert client.get("/api/simulator/status").json()["status"] in ("stopped", "completed")

    final = client.get("/api/simulator/status").json()
    if final["status"] == "stopped":
        assert final["summary"]["outcome"] == "aborted"
        overview = client.get("/api/analytics/overview").json()
        assert overview["totals"]["aborted"] >= 1
        assert (
            overview["totals"]["completed"] + overview["totals"]["aborted"]
            == overview["totals"]["runs"]
        )
