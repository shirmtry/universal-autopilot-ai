"""Convert JUnit XML plus auxiliary step results into an overnight summary JSON.

Failures and errors are never softened: they become FAIL. A missing report is
BLOCKED, an all-skipped suite is SKIPPED and an empty suite is BLOCKED. Extra
non-JUnit steps (Ruff, ESLint, build) are passed as ``--step name=STATUS``.
"""

from __future__ import annotations

import argparse
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.ci.common import STATUSES, check, summarize, utc_now, write_json  # noqa: E402


def _parse_suite(paths: list[str]) -> tuple[dict, list[dict], list[dict], list[dict], list[str]]:
    totals = {"tests": 0, "failures": 0, "errors": 0, "skipped": 0, "time_s": 0.0}
    failed: list[dict] = []
    skipped: list[dict] = []
    passed: list[dict] = []
    missing: list[str] = []
    for raw in paths:
        path = Path(raw)
        if not path.is_file():
            missing.append(raw)
            continue
        root = ET.parse(path).getroot()
        suites = [root] if root.tag == "testsuite" else list(root.iter("testsuite"))
        for suite in suites:
            totals["tests"] += int(suite.get("tests", 0))
            totals["failures"] += int(suite.get("failures", 0))
            totals["errors"] += int(suite.get("errors", 0))
            totals["skipped"] += int(suite.get("skipped", 0))
            totals["time_s"] += float(suite.get("time", 0.0))
        for case in root.iter("testcase"):
            name = f"{case.get('classname', '')}::{case.get('name', '')}"
            record = {
                "name": name,
                "file": case.get("file"),
                "time_s": round(float(case.get("time", 0.0)), 3),
            }
            failure = case.find("failure")
            error = case.find("error")
            skip = case.find("skipped")
            if failure is not None or error is not None:
                node = failure if failure is not None else error
                record["status"] = "FAIL"
                record["message"] = (node.get("message") or node.text or "").strip()[:500]
                failed.append(record)
            elif skip is not None:
                record["status"] = "SKIPPED"
                record["message"] = (skip.get("message") or skip.text or "").strip()[:200]
                skipped.append(record)
            else:
                record["status"] = "PASS"
                passed.append(record)
    totals["time_s"] = round(totals["time_s"], 2)
    return totals, failed, skipped, passed, missing


def _parse_steps(values: list[str]) -> tuple[list[dict], list[str]]:
    steps: list[dict] = []
    errors: list[str] = []
    for raw in values:
        name, _, status = raw.partition("=")
        status = status.upper()
        if not name or status not in STATUSES:
            errors.append(f"invalid step '{raw}' (expected name in {STATUSES})")
            continue
        steps.append({"name": name, "status": status})
    return steps, errors


def run(kind: str, xml_paths: list[str], steps: list[dict]) -> dict:
    totals, failed, skipped, passed, missing = _parse_suite(xml_paths)
    checks: list[dict] = []
    checks.append(
        check(
            "junit_reports_present",
            not missing and totals["tests"] > 0,
            {"missing": missing, "tests": totals["tests"]},
        )
    )
    checks.append(
        check(
            "junit_no_failures",
            totals["failures"] == 0 and totals["errors"] == 0,
            {
                "failures": totals["failures"],
                "errors": totals["errors"],
            },
        )
    )
    for step in steps:
        checks.append(check(f"step_{step['name']}", step["status"] == "PASS", step["status"]))

    if missing or totals["tests"] == 0:
        status = "BLOCKED"
    elif totals["failures"] or totals["errors"]:
        status = "FAIL"
    elif any(step["status"] == "FAIL" for step in steps):
        status = "FAIL"
    elif passed == [] and skipped:
        status = "SKIPPED"
    else:
        status = "PASS"
    # summarize() is not used for the top status: skipped-only suites must stay SKIPPED.
    if status == "PASS" and summarize(checks) != "PASS":
        status = "FAIL"
    return {
        "kind": kind,
        "status": status,
        "generated_at": utc_now(),
        "junit": {"files": xml_paths, "totals": totals},
        "steps": steps,
        "counts": {
            "passed": len(passed),
            "failed": len(failed),
            "skipped": len(skipped),
        },
        "failed_tests": failed,
        "skipped_tests": skipped,
        "missing_reports": missing,
        "checks": checks,
        "simulation_only": True,
        "real_vehicle_control": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kind", required=True, choices=("backend", "frontend", "simulation"))
    parser.add_argument("--xml", action="append", default=[], help="JUnit XML path (repeatable)")
    parser.add_argument("--step", action="append", default=[], help="name=STATUS (repeatable)")
    parser.add_argument("--out", required=True)
    parser.add_argument("--print", action="store_true", dest="echo")
    args = parser.parse_args()
    steps, errors = _parse_steps(args.step)
    payload = run(args.kind, args.xml, steps)
    if errors:
        payload["status"] = "FAIL"
        payload["step_errors"] = errors
    write_json(args.out, payload)
    if args.echo:
        print(
            json.dumps(
                {
                    "kind": payload["kind"],
                    "status": payload["status"],
                    "totals": payload["junit"]["totals"],
                    "failed": len(payload["failed_tests"]),
                    "skipped": len(payload["skipped_tests"]),
                },
                indent=2,
            )
        )
    return 0 if payload["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
