"""Verify evidence packages (manifest, SHA-256 checksums, JSON schema).

Usage:
    python scripts/verify_evidence.py reports            # verify existing run dirs
    python scripts/verify_evidence.py --self-test        # generate + verify a temp run

Exit codes: 0 = all valid, 1 = at least one invalid, 2 = nothing to verify.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from backend.app.core.config import Settings  # noqa: E402
from backend.app.services.evidence_integrity import MANIFEST_NAME, verify_evidence  # noqa: E402
from backend.app.v3.evidence import SCHEMA as V3_SCHEMA  # noqa: E402
from backend.app.v3.evidence import verify_v3_evidence  # noqa: E402
from simulation.carla.evidence import SCHEMA as V3_1_SCHEMA  # noqa: E402
from simulation.carla.evidence import verify_v3_1_evidence  # noqa: E402


def _verify_package(run_dir: Path) -> dict:
    try:
        schema = json.loads((run_dir / MANIFEST_NAME).read_text(encoding="utf-8")).get("schema")
    except (json.JSONDecodeError, OSError):
        schema = None
    if schema == V3_SCHEMA:
        return verify_v3_evidence(run_dir)
    if schema == V3_1_SCHEMA:
        return verify_v3_1_evidence(run_dir)
    return verify_evidence(run_dir)


def _verify_directory(directory: Path) -> int:
    run_dirs = sorted({path.parent for path in directory.rglob(MANIFEST_NAME)})
    if not run_dirs:
        print(f"no evidence packages with {MANIFEST_NAME} found under {directory}")
        return 2
    failures = 0
    for run_dir in run_dirs:
        result = _verify_package(run_dir)
        status = "PASS" if result["valid"] else "FAIL"
        print(f"[{status}] {run_dir}")
        if not result["valid"]:
            failures += 1
            for error in result["errors"] + result["schema_errors"]:
                print(f"  - {error}")
    print(f"{len(run_dirs) - failures}/{len(run_dirs)} evidence packages valid")
    return 0 if failures == 0 else 1


def _self_test() -> int:
    from backend.app.services.run_service import run_scenario
    from backend.app.storage.database import create_database

    with tempfile.TemporaryDirectory(prefix="uaa-evidence-") as tmp:
        settings = Settings(
            db_path=Path(tmp) / "evidence.db",
            reports_dir=Path(tmp) / "reports",
            database_url=None,
        )
        settings.ensure_directories()
        db = create_database(settings)
        try:
            result = run_scenario(db, settings, "scn_highway")
            run_id = result["run_id"]
        finally:
            db.close()
        run_dir = Path(settings.reports_dir) / run_id
        report = verify_evidence(run_dir)
        print(json.dumps({k: v for k, v in report.items() if k != "files"}, indent=2))
        print(f"run: {run_id}")
        print(f"files: {len(report['files'])} checked")
        if not report["valid"]:
            return 1
        print("self-test evidence package verified")
        return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", nargs="?", default="reports", help="reports directory")
    parser.add_argument("--self-test", action="store_true", help="generate and verify a temp run")
    args = parser.parse_args()
    if args.self_test:
        return _self_test()
    return _verify_directory(Path(args.path))


if __name__ == "__main__":
    sys.exit(main())
