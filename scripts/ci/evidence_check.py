"""Hash every overnight evidence file and verify existing V3.1 evidence packages.

The manifest is written to ``reports/overnight/evidence-manifest.json`` and then
re-read to confirm each SHA-256. Fixture artifacts are hashed but are never
relabelled as live CARLA evidence; only genuine ``reports/v3_1/runs`` packages
are checked with the V3.1 verifier.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.ci.common import check, sha256_file, summarize, utc_now, write_json  # noqa: E402

DEFAULT_DIRS = (
    "reports/overnight",
    "frontend/screenshots",
    "frontend/playwright-results",
)
SELF_FILES = {"evidence-manifest.json", "evidence-verification.json"}


def _collect(directories: list[str]) -> tuple[list[Path], list[str]]:
    files: list[Path] = []
    missing: list[str] = []
    for raw in directories:
        directory = Path(raw)
        if not directory.exists():
            missing.append(raw)
            continue
        if directory.is_file():
            files.append(directory)
            continue
        for path in sorted(directory.rglob("*")):
            if path.is_file() and path.name not in SELF_FILES:
                files.append(path)
    return files, missing


def _verify_v3_1(run_dirs: list[str]) -> list[dict]:
    from simulation.carla.evidence import verify_v3_1_evidence

    results = []
    for raw in run_dirs:
        path = Path(raw)
        if not path.is_dir():
            results.append({"path": raw, "valid": False, "errors": ["run directory missing"]})
            continue
        results.append({"path": raw, **verify_v3_1_evidence(path)})
    return results


def run(directories: list[str], run_dirs: list[str], manifest_path: str, out: str) -> dict:
    files, missing = _collect(directories)
    entries = []
    for path in files:
        try:
            entries.append(
                {
                    "path": str(path.relative_to(REPO_ROOT))
                    if path.is_relative_to(REPO_ROOT)
                    else str(path),
                    "bytes": path.stat().st_size,
                    "sha256": sha256_file(path),
                }
            )
        except OSError as exc:
            entries.append({"path": str(path), "bytes": None, "sha256": None, "error": str(exc)})

    manifest = {
        "generated_at": utc_now(),
        "directories": directories,
        "file_count": len(entries),
        "total_bytes": sum(entry["bytes"] or 0 for entry in entries),
        "files": entries,
        "note": (
            "Fixture artifacts are hashed for integrity only; data_source stays fixture "
            "and is never reported as live CARLA evidence."
        ),
    }
    manifest_file = write_json(manifest_path, manifest)
    if not manifest_file.is_absolute():
        manifest_file = (REPO_ROOT / manifest_file).resolve()

    # Re-read the written manifest and recompute every digest before trusting it.
    reloaded = json.loads(manifest_file.read_text(encoding="utf-8"))
    mismatched = []
    for entry in reloaded.get("files", []):
        path = Path(entry["path"])
        if not path.is_absolute():
            path = REPO_ROOT / path
        if not path.is_file() or sha256_file(path) != entry["sha256"]:
            mismatched.append(entry["path"])

    packages = _verify_v3_1(run_dirs)
    invalid_packages = [item for item in packages if not item.get("valid")]
    checks = [
        check("evidence_files_present", bool(entries), len(entries)),
        check(
            "evidence_hashes_stable",
            not mismatched and all(entry.get("sha256") for entry in entries),
            mismatched,
        ),
        check(
            "v3_1_evidence_packages_valid",
            not invalid_packages,
            {"checked": len(packages), "invalid": [item["path"] for item in invalid_packages]},
        ),
    ]
    payload = {
        "kind": "evidence",
        "status": "PASS"
        if entries and summarize(checks) == "PASS"
        else ("BLOCKED" if not entries else "FAIL"),
        "generated_at": utc_now(),
        "manifest": str(manifest_file.relative_to(REPO_ROOT)),
        "manifest_sha256": sha256_file(manifest_file),
        "file_count": len(entries),
        "total_bytes": manifest["total_bytes"],
        "missing_directories": missing,
        "mismatched_files": mismatched,
        "v3_1_packages": packages,
        "checks": checks,
        "simulation_only": True,
        "real_vehicle_control": False,
    }
    write_json(out, payload)
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dir", action="append", default=[], help="evidence directory (repeatable)"
    )
    parser.add_argument("--run", action="append", default=[], help="V3.1 run dir (repeatable)")
    parser.add_argument("--manifest", default="reports/overnight/evidence-manifest.json")
    parser.add_argument("--out", default="reports/overnight/evidence-verification.json")
    parser.add_argument("--print", action="store_true", dest="echo")
    args = parser.parse_args()
    payload = run(
        args.dir or list(DEFAULT_DIRS),
        args.run,
        args.manifest,
        args.out,
    )
    if args.echo:
        print(
            json.dumps(
                {
                    "status": payload["status"],
                    "files": payload["file_count"],
                    "mismatched": payload["mismatched_files"],
                    "v3_1_packages": len(payload["v3_1_packages"]),
                },
                indent=2,
            )
        )
    return 0 if payload["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
