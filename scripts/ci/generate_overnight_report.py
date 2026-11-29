"""Assemble the overnight mission report from real workflow outputs only.

Missing, skipped and blocked results stay visible. ``BLOCKED`` is never emitted
as ``PASS``: CARLA live and closed-loop AI stay blocked on hosts without the
authorized GPU runner, while the software/fixture pipeline can still pass.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.ci.common import (  # noqa: E402
    OVERNIGHT_DIR,
    github_metadata,
    read_json,
    summarize,
    utc_now,
    write_json,
)

FIXTURE_STATUSES = {"PASS", "FAIL", "BLOCKED", "SKIPPED", "NOT_IMPLEMENTED"}
ARTIFACTS = {
    "HUYTKING-OVERNIGHT-REPORT": "reports/overnight (FINAL_REPORT.md, summary.json, hardware.json, *-results.json)",
    "HUYTKING-BACKEND-RESULTS": "backend-test-results.xml, backend-summary.json, reports/overnight/backend-results.json",
    "HUYTKING-FRONTEND-RESULTS": "frontend-test-results.xml, playwright-results/, screenshots/, reports/overnight/frontend-results.json",
    "HUYTKING-SIMULATION-EVIDENCE": "reports/overnight/simulation-results.json, sensor-results.json, ai-results.json, evidence-manifest.json",
    "HUYTKING-CARLA-LIVE-EVIDENCE": "GPU-runner-only CARLA live captures (absent when the live gate is BLOCKED)",
}
REQUIRED_CAPABILITIES = (
    "backend",
    "frontend",
    "playwright",
    "virtual_vehicle",
    "camera",
    "lidar",
    "synchronization",
    "safety",
    "evidence",
    "security",
)


def _load(name: str) -> dict:
    payload = read_json(OVERNIGHT_DIR / name)
    if not payload:
        return {"status": "BLOCKED", "missing": True, "source": name}
    payload.setdefault("source", name)
    return payload


def _status(payload: dict, default: str = "BLOCKED") -> str:
    status = str(payload.get("status") or default).upper()
    return status if status in FIXTURE_STATUSES else "FAIL"


def _capability(status: str, detail: str, source: str) -> dict:
    return {"status": status, "detail": detail, "source": source}


def _group_status(sensor: dict, group: str) -> dict:
    checks = (sensor.get("groups") or {}).get(group) or []
    if not checks:
        return _capability("BLOCKED", "no fixture checks were produced", "sensor-results.json")
    status = summarize(checks)
    failed = [item["name"] for item in checks if item["status"] != "PASS"]
    return _capability(
        status,
        f"{len(checks)} checks" + (f"; failed: {', '.join(failed)}" if failed else ""),
        "sensor-results.json",
    )


def _named_checks(payload: dict, prefixes: tuple[str, ...]) -> list[dict]:
    return [
        item
        for item in payload.get("checks", [])
        if any(str(item.get("name", "")).startswith(prefix) for prefix in prefixes)
    ]


def _safety_status(simulation: dict, ai: dict) -> dict:
    checks = _named_checks(simulation, ("safety_", "emergency_"))
    checks += _named_checks(ai, ("ai_safety_", "ai_emergency_"))
    if not checks:
        return _capability("BLOCKED", "no safety checks were produced", "simulation/ai results")
    failed = [item["name"] for item in checks if item["status"] != "PASS"]
    return _capability(
        summarize(checks),
        f"{len(checks)} checks" + (f"; failed: {', '.join(failed)}" if failed else ""),
        "simulation-results.json + ai-results.json",
    )


def _carla_live(hardware: dict, live: dict) -> dict:
    if live and not live.get("missing"):
        return _capability(
            _status(live), live.get("reason", "live workflow result"), "carla-live-results.json"
        )
    level = hardware.get("level", "UNKNOWN")
    reason = hardware.get("reason", "hardware preflight did not run").rstrip(".")
    return _capability(
        "BLOCKED",
        f"{level}: {reason}. GPU runner labels self-hosted,carla,gpu,linux,x64 are required.",
        "hardware.json",
    )


def _ai_capabilities(ai: dict, live: dict) -> tuple[dict, dict, dict]:
    model = ai.get("model_status", "MODEL_NOT_INSTALLED")
    weights_present = bool(ai.get("model", {}).get("installed"))
    model_cap = _capability(
        "PASS" if weights_present else "NOT_IMPLEMENTED",
        f"{model}; registry ids: {', '.join(ai.get('model', {}).get('registry_ids', [])) or 'none'}",
        "ai-results.json",
    )
    controller_cap = _capability(
        _status({"status": ai.get("controller_status", "BLOCKED")}),
        "deterministic local-simulator planner/controller contract (fixture)",
        "ai-results.json",
    )
    live_closed_loop = (live or {}).get("ai_closed_loop_status")
    if live_closed_loop == "AI_CLOSED_LOOP_PASS":
        loop_cap = _capability(
            "PASS", "project controller completed a CARLA live scenario", "carla-live-results.json"
        )
    else:
        loop_cap = _capability(
            "BLOCKED",
            ai.get("ai_closed_loop_reason", "no live CARLA closed-loop scenario was executed"),
            "ai-results.json",
        )
    return model_cap, controller_cap, loop_cap


def _collect_tests(backend: dict, frontend: dict, playwright: dict) -> tuple[list, list]:
    failed: list[dict] = []
    skipped: list[dict] = []
    for payload in (backend, frontend, playwright):
        source = payload.get("source", "unknown")
        for item in payload.get("failed_tests", []):
            failed.append({**item, "suite": source})
        for item in payload.get("skipped_tests", []):
            skipped.append({**item, "suite": source})
    return failed, skipped


def _blocked_items(capabilities: dict, results: dict) -> list[dict]:
    items = []
    for name, capability in capabilities.items():
        if capability["status"] == "BLOCKED":
            items.append({"capability": name, "reason": capability["detail"]})
    for name, payload in results.items():
        checks = payload.get("checks")
        if not isinstance(checks, list):
            continue
        for item in checks:
            if item.get("status") == "BLOCKED":
                items.append(
                    {
                        "capability": name,
                        "check": item["name"],
                        "reason": item.get("detail", ""),
                    }
                )
    return items


def _overall(capabilities: dict) -> tuple[str, list[str], list[str]]:
    failed = [name for name in REQUIRED_CAPABILITIES if capabilities[name]["status"] == "FAIL"]
    blocked = [name for name in REQUIRED_CAPABILITIES if capabilities[name]["status"] == "BLOCKED"]
    conditional = [
        name
        for name in ("carla_live", "ai_model", "ai_closed_loop")
        if capabilities[name]["status"] in ("BLOCKED", "NOT_IMPLEMENTED")
    ]
    if failed:
        return "FAIL", failed, blocked + conditional
    if blocked:
        return "BLOCKED", failed, blocked + conditional
    return "PASS", failed, blocked + conditional


def _next_milestone(capabilities: dict, summary_status: str) -> str:
    if capabilities["carla_live"]["status"] != "PASS":
        return (
            "Cấp một runner GPU tự host đã được ủy quyền với nhãn "
            "self-hosted,carla,gpu,linux,x64 và CARLA_LIVE_ENABLED=true để chạy "
            "CARLA_LIVE_VIRTUAL_VEHICLE_TEST thật; sau đó mở khóa AI closed-loop."
        )
    if capabilities["ai_closed_loop"]["status"] != "PASS":
        return "Nối bộ điều khiển của dự án vào một kịch bản CARLA live và chỉ báo AI_CLOSED_LOOP_PASS khi hoàn tất thật."
    if summary_status == "PASS":
        return "Mở rộng bộ kịch bản CARLA live ban đêm và theo dõi độ ổn định nhiều đêm."
    return "Khắc phục các mục FAIL/BLOCKED trong báo cáo trước khi mở rộng phạm vi."


def build() -> dict:
    hardware = _load("hardware.json")
    backend = _load("backend-results.json")
    frontend = _load("frontend-results.json")
    playwright = _load("playwright-results.json")
    simulation = _load("simulation-results.json")
    sensor = _load("sensor-results.json")
    ai = _load("ai-results.json")
    evidence = _load("evidence-verification.json")
    security = _load("secret-scan.json")
    live = read_json(OVERNIGHT_DIR / "carla-live-results.json")

    results = {
        "hardware": hardware,
        "backend": backend,
        "frontend": frontend,
        "playwright": playwright,
        "simulation": simulation,
        "sensor": sensor,
        "ai": ai,
        "evidence": evidence,
        "security": security,
    }
    ai_model, ai_controller, ai_closed_loop = _ai_capabilities(ai, live)
    capabilities = {
        "backend": _capability(_status(backend), _test_detail(backend), "backend-results.json"),
        "frontend": _capability(_status(frontend), _test_detail(frontend), "frontend-results.json"),
        "playwright": _capability(
            _status(playwright), _test_detail(playwright), "playwright-results.json"
        ),
        "virtual_vehicle": _capability(
            _status(simulation),
            f"{simulation.get('label', 'FIXTURE_VIRTUAL_VEHICLE_TEST')} (fixture, never live)",
            "simulation-results.json",
        ),
        "camera": _group_status(sensor, "rgb"),
        "lidar": _group_status(sensor, "lidar"),
        "synchronization": _group_status(sensor, "synchronization"),
        "carla_live": _carla_live(hardware, live),
        "ai_model": ai_model,
        "ai_controller": ai_controller,
        "ai_closed_loop": ai_closed_loop,
        "safety": _safety_status(simulation, ai),
        "evidence": _capability(
            _status(evidence),
            f"{evidence.get('file_count', 0)} files hashed",
            "evidence-verification.json",
        ),
        "security": _capability(
            _status(security),
            f"{security.get('files_scanned', 0)} files scanned",
            "secret-scan.json",
        ),
    }
    overall, failed_caps, blocked_caps = _overall(capabilities)
    failed_tests, skipped_tests = _collect_tests(backend, frontend, playwright)
    metadata = github_metadata()
    mission_id = os.environ.get("OVERNIGHT_MISSION_ID") or metadata["mission_id"]
    summary = {
        "mission_id": mission_id,
        "generated_at": utc_now(),
        "repository": metadata["repository"],
        "branch": metadata["branch"],
        "commit_sha": metadata["commit_sha"],
        "runner": {
            "type": metadata["runner_type"],
            "os": metadata["runner_os"],
            "name": metadata["runner_name"],
        },
        "workflow": metadata["workflow"],
        "run_id": metadata["run_id"],
        "run_url": metadata["run_url"],
        "overall_status": overall,
        "failed_capabilities": failed_caps,
        "blocked_capabilities": blocked_caps,
        "hardware": {
            "level": hardware.get("level", "UNKNOWN"),
            "reason": hardware.get("reason", hardware.get("missing", "")),
            "ram_gb": hardware.get("checks", {}).get("ram_gb"),
            "gpu_vram_gb": hardware.get("checks", {}).get("gpu_vram_gb"),
            "carla_live_allowed": hardware.get("carla_live_allowed", False),
        },
        "carla_live_status": capabilities["carla_live"]["status"],
        "capabilities": capabilities,
        "tests": {
            "backend": backend.get("junit", {}).get("totals", {}),
            "frontend": frontend.get("junit", {}).get("totals", {}),
            "playwright": playwright.get("junit", {}).get("totals", {}),
            "failed": failed_tests,
            "skipped": skipped_tests,
        },
        "blocked_tests": _blocked_items(capabilities, results),
        "artifacts": ARTIFACTS,
        "next_milestone": _next_milestone(capabilities, overall),
        "simulation_only": True,
        "real_vehicle_control": False,
    }
    return {"summary": summary, "results": results, "metadata": metadata}


def _test_detail(payload: dict) -> str:
    totals = payload.get("junit", {}).get("totals", {})
    if payload.get("missing"):
        return f"missing {payload.get('source')}"
    return (
        f"{totals.get('tests', 0)} tests, {totals.get('failures', 0)} failures, "
        f"{totals.get('errors', 0)} errors, {totals.get('skipped', 0)} skipped"
    )


def _summary_table(capabilities: dict) -> str:
    rows = ["| Hạng mục | Trạng thái | Chi tiết |", "| --- | --- | --- |"]
    for name, capability in capabilities.items():
        rows.append(f"| {name} | **{capability['status']}** | {capability['detail']} |")
    return "\n".join(rows)


def render_markdown(summary: dict) -> str:
    tests = summary["tests"]
    runner = summary["runner"]
    lines = [
        "# BÁO CÁO ĐÊM — UNIVERSAL AUTOPILOT AI",
        "",
        f"- **Mission ID:** `{summary['mission_id']}`",
        f"- **Repository:** `{summary['repository']}`",
        f"- **Branch:** `{summary['branch']}`",
        f"- **Commit SHA:** `{summary['commit_sha'] or 'local'}`",
        f"- **Runner:** {runner['type']} / {runner['os']} / {runner['name']}",
        f"- **Workflow:** `{summary['workflow']}` — {summary['run_url'] or 'local run'}",
        "",
        f"## Trạng thái tổng: **{summary['overall_status']}**",
        "",
        _summary_table(summary["capabilities"]),
        "",
        "## Phần cứng và CARLA",
        "",
        f"- Cấp phần cứng: **{summary['hardware']['level']}**",
        f"- Lý do: {summary['hardware']['reason']}",
        f"- RAM: {summary['hardware']['ram_gb']} GB; VRAM: {summary['hardware']['gpu_vram_gb']} GB",
        f"- CARLA live được phép: {summary['hardware']['carla_live_allowed']}",
        f"- CARLA live status: **{summary['carla_live_status']}**",
        "",
        "## Kiểm thử",
        "",
        f"- Backend: {tests['backend'].get('tests', 0)} tests, "
        f"{tests['backend'].get('failures', 0)} failures, "
        f"{tests['backend'].get('errors', 0)} errors, {tests['backend'].get('skipped', 0)} skipped",
        f"- Frontend: {tests['frontend'].get('tests', 0)} tests, "
        f"{tests['frontend'].get('failures', 0)} failures, "
        f"{tests['frontend'].get('skipped', 0)} skipped",
        f"- Playwright: {tests['playwright'].get('tests', 0)} tests, "
        f"{tests['playwright'].get('failures', 0)} failures, "
        f"{tests['playwright'].get('skipped', 0)} skipped",
        "",
        f"### Test thất bại ({len(tests['failed'])})",
        "",
    ]
    if tests["failed"]:
        lines.extend(
            f"- `{item['suite']}` {item['name']}: {item.get('message', '')}"
            for item in tests["failed"]
        )
    else:
        lines.append("- Không có.")
    lines.extend(["", f"### Test bị bỏ qua ({len(tests['skipped'])})", ""])
    if tests["skipped"]:
        lines.extend(
            f"- `{item['suite']}` {item['name']}: {item.get('message', '')}"
            for item in tests["skipped"]
        )
    else:
        lines.append("- Không có.")
    lines.extend(["", f"### Mục BLOCKED ({len(summary['blocked_tests'])})", ""])
    if summary["blocked_tests"]:
        lines.extend(
            f"- **{item['capability']}**: {item.get('check', '')} {item.get('reason', '')}".rstrip()
            for item in summary["blocked_tests"]
        )
    else:
        lines.append("- Không có.")
    lines.extend(
        [
            "",
            "## Tính toàn vẹn bằng chứng",
            "",
            "- Mọi tệp bằng chứng được băm SHA-256 trong `reports/overnight/evidence-manifest.json`.",
            "- Bằng chứng fixture không bao giờ được gắn nhãn CARLA live.",
            "",
            "## Vị trí artifact",
            "",
        ]
    )
    lines.extend(f"- `{name}`: {location}" for name, location in summary["artifacts"].items())
    lines.extend(
        [
            "",
            "## Giới hạn",
            "",
            "- Không có kết quả CARLA live, camera hay LiDAR thật nếu mục `carla_live` không phải PASS.",
            "- Không có tuyên bố độ chính xác AI; chỉ kiểm tra hợp đồng planner/controller/safety.",
            "- `AI_CLOSED_LOOP_PASS` chỉ xuất hiện khi controller của dự án hoàn tất kịch bản CARLA live.",
            "",
            "## Mốc tiếp theo",
            "",
            f"{summary['next_milestone']}",
            "",
        ]
    )
    return "\n".join(lines)


def render_job_summary(summary: dict) -> str:
    caps = summary["capabilities"]
    run_url = summary["run_url"]
    artifacts = summary["artifacts"]
    artifact_lines = [
        f"- [{name}]({run_url + '#artifacts' if run_url else 'local'}) — {location}"
        for name, location in artifacts.items()
    ]
    return "\n".join(
        [
            "## HUYTKING — OVERNIGHT MISSION",
            "",
            f"**Mission:** `{summary['mission_id']}`  ",
            f"**Commit:** `{summary['commit_sha'] or 'local'}`  ",
            f"**Overall status:** **{summary['overall_status']}**",
            "",
            "| Hạng mục | Trạng thái |",
            "| --- | --- |",
            f"| Backend | **{caps['backend']['status']}** |",
            f"| Frontend | **{caps['frontend']['status']}** |",
            f"| Playwright | **{caps['playwright']['status']}** |",
            f"| Virtual vehicle | **{caps['virtual_vehicle']['status']}** (fixture) |",
            f"| RGB | **{caps['camera']['status']}** |",
            f"| LiDAR | **{caps['lidar']['status']}** |",
            f"| Sensor synchronization | **{caps['synchronization']['status']}** |",
            f"| CARLA live | **{caps['carla_live']['status']}** |",
            f"| AI controller | **{caps['ai_controller']['status']}** |",
            f"| AI closed loop | **{caps['ai_closed_loop']['status']}** |",
            f"| Safety | **{caps['safety']['status']}** |",
            f"| Evidence | **{caps['evidence']['status']}** |",
            "",
            f"**CARLA live:** {caps['carla_live']['detail']}",
            "",
            "**Artifacts**",
            "",
            *artifact_lines,
            "",
        ]
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", default="reports/overnight")
    args = parser.parse_args()
    bundle = build()
    summary = bundle["summary"]
    out_dir = Path(args.out_dir)
    write_json(out_dir / "summary.json", summary)
    write_json(
        out_dir / "workflow-metadata.json",
        {**bundle["metadata"], "mission_id": summary["mission_id"]},
    )
    (out_dir / "FINAL_REPORT.md").write_text(render_markdown(summary), encoding="utf-8")
    (out_dir / "github-step-summary.md").write_text(render_job_summary(summary), encoding="utf-8")
    print(
        json.dumps(
            {
                "overall_status": summary["overall_status"],
                "blocked": summary["blocked_capabilities"],
            },
            indent=2,
        )
    )
    return 0 if summary["overall_status"] in ("PASS", "BLOCKED") else 1


if __name__ == "__main__":
    raise SystemExit(main())
