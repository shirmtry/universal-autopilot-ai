"""V3 evidence packaging must be tamper-evident and schema-checked."""

from __future__ import annotations

import json

from backend.app.v3.evidence import (
    REQUIRED_FILES,
    SCHEMA,
    verify_v3_evidence,
    write_v3_evidence,
)


def _write(tmp_path):
    return write_v3_evidence(
        tmp_path,
        "run_v3_test",
        run_meta={"scenario_id": "scn_test", "source": "local_simulation"},
        metrics={"route_completion_pct": 87.5, "collision_count": 0},
        events=[
            {"t": 0.5, "rule": "sensor_degraded", "severity": "warning"},
            {"t": 1.0, "rule": "lane_invasion", "severity": "warning"},
        ],
        sensor_summary={"lidar": {"points": 512}, "camera": {"available": False}},
    )


def test_written_evidence_verifies(tmp_path):
    written = _write(tmp_path)
    result = verify_v3_evidence(written["path"])

    assert result["valid"] is True
    assert result["manifest_present"] is True
    assert result["schema_errors"] == []
    assert result["errors"] == []
    assert {entry["path"] for entry in result["files"]} == set(REQUIRED_FILES)


def test_manifest_declares_schema_and_required_files(tmp_path):
    written = _write(tmp_path)
    manifest = json.loads((tmp_path / "v3" / "run_v3_test" / "manifest.json").read_text())

    assert manifest["schema"] == SCHEMA
    assert set(manifest["required"]) == set(REQUIRED_FILES)
    assert manifest["manifest_sha256"]
    assert written["path"].endswith("run_v3_test")


def test_tampered_payload_is_rejected(tmp_path):
    written = _write(tmp_path)
    target = tmp_path / "v3" / "run_v3_test" / "metrics.json"
    payload = json.loads(target.read_text())
    payload["route_completion_pct"] = 100.0
    target.write_text(json.dumps(payload))

    result = verify_v3_evidence(written["path"])

    assert result["valid"] is False
    assert any("sha256 mismatch for metrics.json" == err for err in result["errors"])


def test_missing_manifest_is_rejected(tmp_path):
    written = _write(tmp_path)
    (tmp_path / "v3" / "run_v3_test" / "manifest.json").unlink()

    result = verify_v3_evidence(written["path"])

    assert result["valid"] is False
    assert result["manifest_present"] is False
    assert "manifest.json missing" in result["errors"]


def test_missing_file_is_reported(tmp_path):
    written = _write(tmp_path)
    (tmp_path / "v3" / "run_v3_test" / "events.csv").unlink()

    result = verify_v3_evidence(written["path"])

    assert result["valid"] is False
    assert any(not entry["ok"] for entry in result["files"])


def test_wrong_schema_is_reported(tmp_path):
    written = _write(tmp_path)
    manifest_path = tmp_path / "v3" / "run_v3_test" / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["schema"] = "LEGACY_EVIDENCE"
    manifest_path.write_text(json.dumps(manifest))

    result = verify_v3_evidence(written["path"])

    assert result["valid"] is False
    assert any("schema must be V3_EVIDENCE" in err for err in result["schema_errors"])
