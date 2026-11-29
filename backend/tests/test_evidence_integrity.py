"""Evidence manifest, checksum and schema integrity."""

from __future__ import annotations

import json

from backend.app.services.evidence_integrity import (
    MANIFEST_NAME,
    validate_evidence_document,
    verify_evidence,
)


def _run(client) -> str:
    response = client.post("/api/scenarios/scn_urban_straight/run", json={})
    assert response.status_code == 200, response.text
    return response.json()["run_id"]


def test_evidence_package_verifies(app_client):
    client, _, tmp_path = app_client
    run_id = _run(client)
    response = client.get(f"/api/runs/{run_id}/verify-evidence")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["valid"] is True
    assert body["manifest_present"] is True
    assert body["manifest_ok"] is True
    assert body["schema_errors"] == []
    assert len(body["files"]) == 3
    assert all(entry["ok"] for entry in body["files"])

    manifest_path = tmp_path / "reports" / run_id / MANIFEST_NAME
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["manifest_version"] == "1.0"
    assert manifest["algorithms"]["digest"] == "sha256"
    assert manifest["source_version"]["app_version"] == "0.2.0"
    assert len(manifest["files"]) == 3
    assert manifest["integrity"]["manifest_sha256"]


def test_tampered_metrics_are_detected(app_client):
    client, _, tmp_path = app_client
    run_id = _run(client)
    metrics = tmp_path / "reports" / run_id / "metrics.csv"
    metrics.write_text(metrics.read_text(encoding="utf-8") + "injected,1,unit,x,run,sim,valid\n")

    result = verify_evidence(tmp_path / "reports" / run_id)
    assert result["valid"] is False
    assert any("metrics.csv" in error for error in result["errors"])
    metrics_entry = next(item for item in result["files"] if item["path"] == "metrics.csv")
    assert metrics_entry["ok"] is False
    assert metrics_entry["expected_sha256"] != metrics_entry["actual_sha256"]


def test_tampered_evidence_json_is_detected(app_client):
    client, _, tmp_path = app_client
    run_id = _run(client)
    evidence_path = tmp_path / "reports" / run_id / "evidence.json"
    document = json.loads(evidence_path.read_text(encoding="utf-8"))
    document["success"] = not document["success"]
    evidence_path.write_text(json.dumps(document, indent=2), encoding="utf-8")

    result = verify_evidence(tmp_path / "reports" / run_id)
    assert result["valid"] is False
    evidence_entry = next(item for item in result["files"] if item["path"] == "evidence.json")
    assert evidence_entry["ok"] is False


def test_manifest_endpoint_is_served(app_client):
    client, _, _ = app_client
    run_id = _run(client)
    response = client.get(f"/api/reports/{run_id}/file/{MANIFEST_NAME}")
    assert response.status_code == 200
    body = json.loads(response.content)
    assert body["run_id"] == run_id


def test_schema_validator_flags_missing_and_wrong_types():
    errors = validate_evidence_document({})
    assert any("missing required field 'evidence_version'" in error for error in errors)

    valid_document = {
        "evidence_version": "2.0",
        "schema_version": "2.0",
        "generated_at": "2026-01-01T00:00:00Z",
        "generator": "test",
        "source_version": {},
        "safety_boundary": "simulation only",
        "run": {
            "run_id": "run_1",
            "status": "completed",
            "perception_mode": "ground_truth",
            "seed": 1,
            "model_id": "m",
        },
        "scenario": None,
        "vehicle_profile": None,
        "model": None,
        "random_seed": 1,
        "event_timeline": [],
        "metrics": [{"name": "x", "value": 1.0}],
        "metric_summary": {},
        "checks": [],
        "outcome": "pass",
        "success": True,
        "artifacts": {},
    }
    assert validate_evidence_document(valid_document) == []

    bad_bool_seed = dict(valid_document, random_seed=True)
    assert any("random_seed" in error for error in validate_evidence_document(bad_bool_seed))


def test_manifest_entry_without_path_is_reported(app_client):
    client, _, tmp_path = app_client
    run_id = _run(client)
    run_dir = tmp_path / "reports" / run_id
    manifest_path = run_dir / MANIFEST_NAME
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["files"].append({"sha256": "0" * 64, "role": "evidence", "size_bytes": 0})
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    result = verify_evidence(run_dir)
    assert result["valid"] is False
    assert "manifest entry without a file path" in result["errors"]
