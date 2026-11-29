"""Shared helpers for the overnight GitHub Actions validation scripts.

Every script writes machine-readable JSON with an explicit ``status`` drawn from
the mission vocabulary. A missing or failed check is never upgraded to PASS.
"""

from __future__ import annotations

import hashlib
import json
import os
from datetime import UTC, datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
OVERNIGHT_DIR = REPO_ROOT / "reports" / "overnight"
STATUSES = ("PASS", "FAIL", "BLOCKED", "SKIPPED", "NOT_IMPLEMENTED")


def utc_now() -> str:
    return datetime.now(UTC).isoformat()


def write_json(path: str | Path, payload: dict) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(payload, indent=2, default=str) + "\n", encoding="utf-8")
    return target


def read_json(path: str | Path, default: dict | None = None) -> dict:
    target = Path(path)
    if not target.is_file():
        return dict(default or {})
    return json.loads(target.read_text(encoding="utf-8"))


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def check(name: str, ok: bool, detail: object = "") -> dict:
    return {"name": name, "status": "PASS" if ok else "FAIL", "detail": detail}


def summarize(checks: list[dict]) -> str:
    return "PASS" if all(item["status"] == "PASS" for item in checks) else "FAIL"


def env_flag(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in ("1", "true", "yes", "on")


def github_metadata() -> dict:
    repository = os.environ.get("GITHUB_REPOSITORY", "shirmtry/universal-autopilot-ai")
    run_id = os.environ.get("GITHUB_RUN_ID", "")
    server = os.environ.get("GITHUB_SERVER_URL", "https://github.com")
    run_url = f"{server}/{repository}/actions/runs/{run_id}" if run_id else None
    return {
        "mission_id": f"overnight-{run_id or datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}",
        "repository": repository,
        "branch": os.environ.get("GITHUB_REF_NAME", "local"),
        "commit_sha": os.environ.get("GITHUB_SHA", ""),
        "runner_type": os.environ.get("OVERNIGHT_RUNNER_TYPE", "github-hosted"),
        "runner_os": os.environ.get("RUNNER_OS", os.name),
        "runner_name": os.environ.get("RUNNER_NAME", "local"),
        "workflow": os.environ.get("GITHUB_WORKFLOW", "local"),
        "run_id": run_id or None,
        "run_url": run_url,
        "generated_at": utc_now(),
        "simulation_only": True,
        "real_vehicle_control": False,
    }
