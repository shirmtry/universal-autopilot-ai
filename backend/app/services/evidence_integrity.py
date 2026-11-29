"""Tamper-evident evidence manifests, schema validation and integrity checks."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from backend.app.core.ids import now_iso
from backend.app.core.version import source_version

MANIFEST_NAME = "manifest.json"
MANIFEST_VERSION = "1.0"
EVIDENCE_SCHEMA_VERSION = "2.0"

# Minimal, explicit schema: these keys and types must always be present. It is
# intentionally conservative so the package fails closed on structural damage.
EVIDENCE_REQUIRED: dict[str, type | tuple[type, ...]] = {
    "evidence_version": str,
    "schema_version": str,
    "generated_at": str,
    "generator": str,
    "source_version": dict,
    "safety_boundary": str,
    "run": dict,
    "scenario": (dict, type(None)),
    "vehicle_profile": (dict, type(None)),
    "model": (dict, type(None)),
    "random_seed": int,
    "event_timeline": list,
    "metrics": list,
    "metric_summary": dict,
    "checks": list,
    "outcome": (str, type(None)),
    "success": (bool, type(None)),
    "artifacts": dict,
}

RUN_REQUIRED: dict[str, type | tuple[type, ...]] = {
    "run_id": str,
    "status": str,
    "perception_mode": str,
    "seed": int,
    "model_id": str,
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _canonical(payload: dict) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")


def validate_evidence_document(document: dict) -> list[str]:
    errors: list[str] = []
    if not isinstance(document, dict):
        return ["evidence document must be a JSON object"]
    for key, expected in EVIDENCE_REQUIRED.items():
        if key not in document:
            errors.append(f"missing required field '{key}'")
            continue
        value = document[key]
        # bool is a subclass of int; reject it where an int is expected.
        if expected is int and isinstance(value, bool):
            errors.append(f"field '{key}' must be int, got bool")
        elif not isinstance(value, expected):
            names = (
                "/".join(t.__name__ for t in expected)
                if isinstance(expected, tuple)
                else expected.__name__
            )
            errors.append(f"field '{key}' must be {names}")
    run = document.get("run")
    if isinstance(run, dict):
        for key, expected in RUN_REQUIRED.items():
            if key not in run:
                errors.append(f"missing run.{key}")
            elif expected is int and isinstance(run[key], bool):
                errors.append(f"run.{key} must be int, got bool")
            elif not isinstance(run[key], expected):
                errors.append(f"run.{key} has wrong type")
    metrics = document.get("metrics")
    if isinstance(metrics, list):
        for index, metric in enumerate(metrics):
            if not isinstance(metric, dict) or "name" not in metric or "value" not in metric:
                errors.append(f"metrics[{index}] must be an object with name and value")
    return errors


def write_manifest(run_dir: Path, run_id: str, files: list[tuple[str, str]]) -> dict:
    """Write manifest.json covering ``files`` as (filename, role) pairs."""
    entries = []
    for name, role in files:
        path = run_dir / name
        entries.append(
            {
                "path": name,
                "role": role,
                "size_bytes": path.stat().st_size,
                "sha256": sha256_file(path),
            }
        )
    manifest = {
        "manifest_version": MANIFEST_VERSION,
        "run_id": run_id,
        "created_at": now_iso(),
        "algorithms": {"digest": "sha256", "encoding": "utf-8"},
        "source_version": source_version(),
        "files": entries,
    }
    manifest["integrity"] = {"manifest_sha256": hashlib.sha256(_canonical(manifest)).hexdigest()}
    (run_dir / MANIFEST_NAME).write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def verify_evidence(run_dir: Path) -> dict:
    """Recompute checksums and schema validity; never raises on missing files."""
    manifest_path = run_dir / MANIFEST_NAME
    result: dict = {
        "valid": False,
        "manifest_present": manifest_path.exists(),
        "manifest_ok": False,
        "schema_errors": [],
        "files": [],
        "errors": [],
    }
    if not manifest_path.exists():
        result["errors"].append("manifest.json is missing")
        return result
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        result["errors"].append(f"manifest.json is not valid JSON: {exc}")
        return result

    integrity = manifest.pop("integrity", {})
    expected_manifest_hash = hashlib.sha256(_canonical(manifest)).hexdigest()
    result["manifest_ok"] = integrity.get("manifest_sha256") == expected_manifest_hash
    if not result["manifest_ok"]:
        result["errors"].append("manifest integrity checksum mismatch")

    for entry in manifest.get("files", []):
        name = entry.get("path", "")
        if not name:
            result["errors"].append("manifest entry without a file path")
            continue
        path = run_dir / name
        exists = path.exists()
        actual_hash = sha256_file(path) if exists else None
        ok = exists and actual_hash == entry.get("sha256")
        result["files"].append(
            {
                "path": name,
                "role": entry.get("role"),
                "ok": ok,
                "expected_sha256": entry.get("sha256"),
                "actual_sha256": actual_hash,
            }
        )
        if not ok:
            result["errors"].append(f"checksum mismatch for '{name}'")

    evidence_path = run_dir / "evidence.json"
    if evidence_path.exists():
        try:
            document = json.loads(evidence_path.read_text(encoding="utf-8"))
            result["schema_errors"] = validate_evidence_document(document)
        except json.JSONDecodeError as exc:
            result["schema_errors"] = [f"evidence.json is not valid JSON: {exc}"]
    else:
        result["schema_errors"] = ["evidence.json is missing"]

    result["valid"] = bool(
        result["manifest_ok"]
        and result["files"]
        and all(entry["ok"] for entry in result["files"])
        and not result["schema_errors"]
    )
    return result
