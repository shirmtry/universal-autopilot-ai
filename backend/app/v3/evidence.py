"""V3 evidence packaging with SHA-256 manifests and integrity verification."""

from __future__ import annotations

import csv
import hashlib
import io
import json
from datetime import UTC, datetime
from pathlib import Path

SCHEMA = "V3_EVIDENCE"
REQUIRED_FILES = (
    "evidence.json",
    "metrics.json",
    "metrics.csv",
    "events.csv",
    "sensor_summary.json",
)


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _csv_rows(rows: list[dict]) -> bytes:
    if not rows:
        return b""
    fields = sorted({key for row in rows for key in row})
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        writer.writerow({key: row.get(key) for key in fields})
    return buffer.getvalue().encode("utf-8")


def write_v3_evidence(
    base_dir: Path,
    run_id: str,
    *,
    run_meta: dict,
    metrics: dict,
    events: list[dict],
    sensor_summary: dict,
) -> dict:
    run_dir = Path(base_dir) / "v3" / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    created_at = datetime.now(UTC).isoformat()

    payloads: dict[str, bytes] = {
        "evidence.json": json.dumps(
            {**run_meta, "run_id": run_id, "created_at": created_at, "schema": SCHEMA},
            indent=2,
            default=str,
        ).encode("utf-8"),
        "metrics.json": json.dumps(metrics, indent=2, default=str).encode("utf-8"),
        "metrics.csv": _csv_rows([{"name": key, "value": value} for key, value in metrics.items()]),
        "events.csv": _csv_rows(events),
        "sensor_summary.json": json.dumps(sensor_summary, indent=2, default=str).encode("utf-8"),
    }
    checksums: dict[str, str] = {}
    file_entries = []
    for name, data in payloads.items():
        (run_dir / name).write_bytes(data)
        digest = _sha256(data)
        checksums[name] = digest
        file_entries.append({"name": name, "sha256": digest, "bytes": len(data)})

    (run_dir / "checksums.json").write_text(json.dumps(checksums, indent=2), encoding="utf-8")
    manifest_files = sorted(file_entries, key=lambda entry: entry["name"])
    manifest = {
        "run_id": run_id,
        "created_at": created_at,
        "schema": SCHEMA,
        "required": list(REQUIRED_FILES),
        "files": manifest_files,
        "manifest_sha256": _sha256(json.dumps(manifest_files, sort_keys=True).encode("utf-8")),
    }
    (run_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return {
        "run_id": run_id,
        "path": str(run_dir),
        "manifest": manifest,
        "files": [entry["name"] for entry in manifest_files],
    }


def verify_v3_evidence(run_dir: Path) -> dict:
    run_dir = Path(run_dir)
    result: dict = {
        "run_id": run_dir.name,
        "valid": False,
        "manifest_present": False,
        "schema_errors": [],
        "errors": [],
        "files": [],
    }
    manifest_path = run_dir / "manifest.json"
    if not manifest_path.exists():
        result["errors"].append("manifest.json missing")
        return result
    result["manifest_present"] = True
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        result["errors"].append(f"manifest.json invalid: {exc}")
        return result
    if manifest.get("schema") != SCHEMA:
        result["schema_errors"].append(f"schema must be {SCHEMA}")
    for required in REQUIRED_FILES:
        if required not in {entry["name"] for entry in manifest.get("files", [])}:
            result["schema_errors"].append(f"required file missing from manifest: {required}")
    manifest_files = manifest.get("files", [])
    recomputed = _sha256(
        json.dumps(sorted(manifest_files, key=lambda e: e["name"]), sort_keys=True).encode("utf-8")
    )
    if manifest.get("manifest_sha256") != recomputed:
        result["errors"].append("manifest self-checksum mismatch")
    checksums_path = run_dir / "checksums.json"
    checksums = {}
    if checksums_path.exists():
        checksums = json.loads(checksums_path.read_text(encoding="utf-8"))
    else:
        result["errors"].append("checksums.json missing")
    for entry in manifest_files:
        name = entry["name"]
        path = run_dir / name
        ok = path.exists()
        actual = _sha256(path.read_bytes()) if ok else None
        if not ok:
            result["errors"].append(f"missing evidence file: {name}")
        elif actual != entry["sha256"]:
            ok = False
            result["errors"].append(f"sha256 mismatch for {name}")
        if checksums.get(name) != entry["sha256"]:
            result["errors"].append(f"checksums.json disagrees for {name}")
        result["files"].append(
            {"path": name, "ok": ok, "expected_sha256": entry["sha256"], "actual_sha256": actual}
        )
    result["valid"] = not result["errors"] and not result["schema_errors"]
    return result
