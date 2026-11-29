"""V3.1 CARLA evidence packaging with SHA-256 manifests.

Only data captured from a live CARLA session is written here. Session metadata
always carries ``data_source: carla_live`` and ``simulation_only: true``.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import UTC, datetime
from pathlib import Path

SCHEMA = "V3_1_EVIDENCE"
REQUIRED_FILES = (
    "run.json",
    "world.json",
    "vehicle.json",
    "sensor_config.json",
    "telemetry.jsonl",
    "events.jsonl",
    "metrics.json",
    "validation_report.json",
)
RUNS_DIR = Path("reports") / "v3_1" / "runs"


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class EvidenceWriter:
    def __init__(self, base_dir: str | Path = RUNS_DIR, run_id: str | None = None):
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        self.run_id = run_id or f"{stamp}_{uuid.uuid4().hex[:8]}"
        self.run_dir = Path(base_dir) / self.run_id
        self.created_at = datetime.now(UTC).isoformat()
        self._started = False
        self._observation_count = 0

    # -------------------------------------------------------------- creation
    def start(self, session) -> dict:
        for sub in ("camera", "lidar", "synchronized_frames"):
            (self.run_dir / sub).mkdir(parents=True, exist_ok=True)
        config = session.config
        connection_status = session.connection.status()
        self._write_json(
            "run.json",
            {
                "run_id": self.run_id,
                "created_at": self.created_at,
                "schema": SCHEMA,
                "session_id": session.session_id,
                "data_source": "carla_live",
                "simulation_only": True,
                "real_vehicle_control": False,
            },
        )
        self._write_json(
            "world.json",
            {
                "map": connection_status.get("map"),
                "server_version": connection_status.get("server_version"),
                "client_version": connection_status.get("client_version"),
                "host": config.host,
                "rpc_port": config.rpc_port,
                "synchronous_mode": connection_status.get("synchronous_mode"),
                "fixed_delta_s": connection_status.get("fixed_delta_s"),
                "render_mode": config.render_mode,
                "profile": config.profile,
            },
        )
        self._write_json(
            "vehicle.json",
            {
                "vehicle": session.vehicle.describe(),
                "simulation_only": True,
                "real_vehicle_control": False,
            },
        )
        self._write_json(
            "sensor_config.json",
            {
                "camera": config.camera_spec(),
                "lidar": config.lidar_spec(),
                "attached": session.sensor_status()["sensors"],
                "labels": {"lidar": "CARLA SIMULATED LIDAR MEASUREMENT"},
            },
        )
        (self.run_dir / "telemetry.jsonl").write_text("", encoding="utf-8")
        (self.run_dir / "events.jsonl").write_text("", encoding="utf-8")
        self._started = True
        return {"run_id": self.run_id, "path": str(self.run_dir)}

    # --------------------------------------------------------------- records
    def record_observation(self, observation: dict) -> str:
        frame = int(observation.get("simulation_frame", self._observation_count))
        path = self.run_dir / "synchronized_frames" / f"frame_{frame:06d}.json"
        path.write_text(json.dumps(observation, indent=2, default=str), encoding="utf-8")
        self._observation_count += 1
        return str(path)

    def record_telemetry(self, telemetry: dict) -> None:
        self._append_jsonl("telemetry.jsonl", telemetry)

    def record_event(self, event: dict) -> None:
        self._append_jsonl("events.jsonl", event)

    def save_camera(self, camera, frame: dict) -> str | None:
        if camera is None or frame is None:
            return None
        return camera.save_png(frame, self.run_dir / "camera")

    def save_lidar(self, lidar, cloud, sample_every: int = 1) -> dict | None:
        if lidar is None or cloud is None:
            return None
        frame = int(cloud.get("frame", -1))
        if sample_every > 1 and frame % sample_every != 0:
            return None
        return lidar.export(cloud, self.run_dir / "lidar")

    # -------------------------------------------------------------- finalize
    def finalize(self, metrics: dict, validation_report: dict) -> dict:
        self._write_json("metrics.json", metrics)
        self._write_json("validation_report.json", validation_report)
        files = []
        checksums: dict[str, str] = {}
        for path in sorted(self.run_dir.rglob("*")):
            if not path.is_file() or path.name in ("manifest.json", "checksums.json"):
                continue
            rel = path.relative_to(self.run_dir).as_posix()
            digest = _sha256(path.read_bytes())
            checksums[rel] = digest
            files.append({"name": rel, "sha256": digest, "bytes": path.stat().st_size})
        (self.run_dir / "checksums.json").write_text(
            json.dumps(checksums, indent=2), encoding="utf-8"
        )
        manifest = {
            "run_id": self.run_id,
            "created_at": self.created_at,
            "schema": SCHEMA,
            "required": list(REQUIRED_FILES),
            "files": files,
            "total_bytes": sum(entry["bytes"] for entry in files),
            "manifest_sha256": _sha256(json.dumps(files, sort_keys=True).encode("utf-8")),
        }
        (self.run_dir / "manifest.json").write_text(
            json.dumps(manifest, indent=2), encoding="utf-8"
        )
        return {
            "run_id": self.run_id,
            "path": str(self.run_dir),
            "manifest": manifest,
            "files": [entry["name"] for entry in files],
        }

    # --------------------------------------------------------------- helpers
    def _write_json(self, name: str, payload: dict) -> None:
        self.run_dir.mkdir(parents=True, exist_ok=True)
        (self.run_dir / name).write_text(
            json.dumps(payload, indent=2, default=str), encoding="utf-8"
        )

    def _append_jsonl(self, name: str, payload: dict) -> None:
        self.run_dir.mkdir(parents=True, exist_ok=True)
        with (self.run_dir / name).open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(payload, default=str) + "\n")


def verify_v3_1_evidence(run_dir: str | Path) -> dict:
    run_dir = Path(run_dir)
    result: dict = {
        "run_id": run_dir.name,
        "valid": False,
        "schema_errors": [],
        "errors": [],
        "files": [],
    }
    manifest_path = run_dir / "manifest.json"
    if not manifest_path.exists():
        result["errors"].append("manifest.json missing")
        return result
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        result["errors"].append(f"manifest.json invalid: {exc}")
        return result
    if manifest.get("schema") != SCHEMA:
        result["schema_errors"].append(f"schema must be {SCHEMA}")
    names = {entry["name"] for entry in manifest.get("files", [])}
    for required in REQUIRED_FILES:
        if required not in names:
            result["schema_errors"].append(f"required file missing from manifest: {required}")
    if manifest.get("run_id") != run_dir.name:
        result["schema_errors"].append("run_id does not match directory name")
    files = manifest.get("files", [])
    recomputed = _sha256(json.dumps(files, sort_keys=True).encode("utf-8"))
    if manifest.get("manifest_sha256") != recomputed:
        result["errors"].append("manifest self-checksum mismatch")
    checksums_path = run_dir / "checksums.json"
    checksums = {}
    if checksums_path.exists():
        checksums = json.loads(checksums_path.read_text(encoding="utf-8"))
    else:
        result["errors"].append("checksums.json missing")
    for entry in files:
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
        result["files"].append({"path": name, "ok": ok, "sha256": actual})
    result["valid"] = not result["errors"] and not result["schema_errors"]
    result["total_bytes"] = sum(entry.get("bytes", 0) for entry in files)
    return result
