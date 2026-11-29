"""End-to-end V3 smoke test: local LiDAR session -> evidence -> tamper detection.

The run is entirely local simulation. No CARLA or SUMO server is contacted, and
no camera frame is fabricated. Exit codes: 0 = pass, 1 = failure.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

SCENARIO_ID = "scn_v3_multi_actor_tracking"


def main() -> int:
    checks: list[dict] = []

    def check(name: str, ok: bool, detail: object = None) -> bool:
        checks.append({"name": name, "ok": bool(ok), "detail": detail})
        print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))
        return bool(ok)

    with tempfile.TemporaryDirectory(prefix="uaa-v3-smoke-") as tmp:
        root = Path(tmp)
        os.environ.update(
            {
                "UAA_ENV": "test",
                "UAA_DB_PATH": str(root / "smoke.db"),
                "UAA_REPORTS_DIR": str(root / "reports"),
                "UAA_ENABLE_CARLA_PROBE": "false",
                "UAA_LOG_LEVEL": "WARNING",
            }
        )

        from fastapi.testclient import TestClient

        from backend.app.main import create_app
        from backend.app.v3.evidence import verify_v3_evidence

        with TestClient(create_app()) as client:
            status = client.get("/api/v3/status")
            body = status.json() if status.status_code == 200 else {}
            check(
                "v3 status reports local LiDAR-only simulation",
                status.status_code == 200
                and body.get("source") == "local_simulation"
                and body.get("sensor_mode") == "lidar_only",
            )
            carla = body.get("capabilities", {}).get("carla", {})
            check(
                "CARLA is not presented as live",
                carla.get("support_status") != "LIVE_SUPPORTED",
                carla.get("reason"),
            )

            started = client.post(
                "/api/v3/sessions/start",
                json={"scenario_id": SCENARIO_ID, "real_time": False, "time_limit": 5.0},
            )
            check("v3 session starts", started.status_code == 200, started.text[:200])
            if started.status_code != 200:
                return _finish(checks)
            session_id = started.json()["session_id"]

            frame = {}
            deadline = time.monotonic() + 30.0
            while time.monotonic() < deadline:
                response = client.get(f"/api/v3/sessions/{session_id}/frame")
                if response.status_code == 200:
                    frame = response.json()
                    if frame.get("frame_id", 0) >= 3:
                        break
                time.sleep(0.1)

            check(
                "simulation produces frames", frame.get("frame_id", 0) >= 3, frame.get("frame_id")
            )
            check(
                "frame is labelled local simulation / lidar_only",
                frame.get("source") == "local_simulation"
                and frame.get("sensor_mode") == "lidar_only",
            )
            check("LiDAR stream is present", frame.get("lidar", {}).get("point_count", 0) > 0)
            check(
                "camera is reported unavailable, not faked",
                frame.get("camera", {}).get("model_status") == "NOT_INSTALLED"
                and frame.get("sensor_health", {}).get("lidar", {}).get("healthy") is True,
            )
            check(
                "fusion stays LiDAR-only",
                frame.get("fusion", {}).get("status_counts", {}).get("fused", 0) == 0
                and frame.get("fusion", {}).get("status_counts", {}).get("camera_only", 0) == 0,
            )

            client.post(f"/api/v3/sessions/{session_id}/stop")
            evidence_response = client.get(f"/api/v3/sessions/{session_id}/evidence")
            check("evidence package is written", evidence_response.status_code == 200)
            if evidence_response.status_code != 200:
                return _finish(checks)
            package = evidence_response.json()
            check(
                "evidence verification passes",
                package.get("verification", {}).get("valid") is True,
                package.get("manifest_sha256"),
            )

            tampered = root / "tampered"
            shutil.copytree(package["path"], tampered)
            metrics = json.loads((tampered / "metrics.json").read_text(encoding="utf-8"))
            metrics["collision_count"] = 0
            metrics["tamper_marker"] = "edited after packaging"
            (tampered / "metrics.json").write_text(json.dumps(metrics), encoding="utf-8")
            tamper_result = verify_v3_evidence(tampered)
            check(
                "tampered evidence is rejected",
                tamper_result["valid"] is False
                and any(
                    "sha256 mismatch for metrics.json" == err for err in tamper_result["errors"]
                ),
            )

        return _finish(checks)


def _finish(checks: list[dict]) -> int:
    passed = sum(1 for entry in checks if entry["ok"])
    summary = {"checks": checks, "passed": passed, "total": len(checks)}
    print(json.dumps(summary, indent=2))
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    sys.exit(main())
