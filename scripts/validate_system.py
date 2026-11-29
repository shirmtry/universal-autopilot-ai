"""Live end-to-end validation against a running Universal Autopilot AI server.

Usage:
    python scripts/validate_system.py [base_url]

The script exercises the HTTP API only (no direct imports of app code), records honest
pass/fail results, and writes reports/validation-summary.json for the release report.
"""

from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000").rstrip("/")
SUMMARY_PATH = "reports/validation-summary.json"
results: list[dict] = []


def call(
    method: str, path: str, payload: dict | None = None, timeout: float = 30.0
) -> tuple[int, dict | list | str]:
    data = json.dumps(payload).encode() if payload is not None else None
    request = urllib.request.Request(
        f"{BASE}{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data else {},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read().decode("utf-8")
            content_type = response.headers.get("Content-Type", "")
            if "json" in content_type:
                return response.status, json.loads(body)
            return response.status, body
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8")
        try:
            parsed: dict | list | str = json.loads(body)
        except json.JSONDecodeError:
            parsed = body
        return exc.code, parsed


def record(name: str, passed: bool, detail: str) -> None:
    results.append({"check": name, "passed": passed, "detail": detail})
    print(f"[{'PASS' if passed else 'FAIL'}] {name}: {detail}")


def main() -> int:
    status, health = call("GET", "/api/health")
    record(
        "health",
        status == 200 and health.get("status") == "ok",
        f"status={status} db={health.get('database') if isinstance(health, dict) else '?'}",
    )

    status, system = call("GET", "/api/system/status")
    record(
        "system_status",
        status == 200 and system.get("backend", {}).get("status") == "ok",
        f"python={system.get('resources', {}).get('python')} cpu={system.get('resources', {}).get('cpu_count')}",
    )

    status, simulators = call("GET", "/api/simulators")
    local = (
        next((item for item in simulators if item["id"] == "local"), None)
        if status == 200
        else None
    )
    record(
        "simulators",
        bool(local and local.get("available") and not local.get("real_vehicle_control")),
        f"ids={[item['id'] for item in simulators] if status == 200 else status}",
    )

    _, scenarios = call("GET", "/api/scenarios")
    record("scenario_library", len(scenarios) == 20, f"{len(scenarios)} scenarios")
    _, profiles = call("GET", "/api/vehicles")
    record(
        "vehicle_profiles",
        len(profiles) == 10 and all(p.get("simulated") for p in profiles),
        f"{len(profiles)} virtual profiles",
    )
    _, maps = call("GET", "/api/maps")
    record("map_library", len(maps) >= 6, f"{len(maps)} maps")
    _, models = call("GET", "/api/models")
    record("model_registry", len(models) >= 1, f"{len(models)} registered models")
    _, definitions = call("GET", "/api/metrics/definitions")
    record(
        "metric_definitions",
        all(d.get("formula") and d.get("unit") for d in definitions),
        f"{len(definitions)} defined metrics",
    )

    scenario_runs: list[dict] = []
    for scenario in scenarios:
        scenario_id = scenario["scenario_id"]
        started = time.time()
        status, result = call("POST", f"/api/scenarios/{scenario_id}/run", {}, timeout=120)
        elapsed = round(time.time() - started, 2)
        if status != 200 or not isinstance(result, dict):
            record(f"scenario:{scenario_id}", False, f"HTTP {status}")
            scenario_runs.append({"scenario_id": scenario_id, "http_status": status})
            continue
        metrics = result.get("metrics") or {}
        evidence_files = (result.get("evidence") or {}).get("files") or []
        passed = bool(result.get("run_id")) and bool(evidence_files)
        record(
            f"scenario:{scenario_id}",
            passed,
            f"outcome={result.get('outcome')} collisions={metrics.get('collision_count')} "
            f"completion={metrics.get('route_completion_pct')}% evidence={len(evidence_files)} files {elapsed}s",
        )
        scenario_runs.append(
            {
                "scenario_id": scenario_id,
                "run_id": result.get("run_id"),
                "outcome": result.get("outcome"),
                "success": result.get("success"),
                "done_reason": result.get("done_reason"),
                "collision_count": metrics.get("collision_count"),
                "route_completion_pct": metrics.get("route_completion_pct"),
                "emergency_stop_events": metrics.get("emergency_stop_events"),
                "duration_s": elapsed,
                "evidence_files": evidence_files,
            }
        )

    completed = [run for run in scenario_runs if run.get("run_id")]
    record("all_scenarios_executed", len(completed) == 20, f"{len(completed)}/20 produced evidence")

    if completed:
        first = completed[0]
        run_id = first["run_id"]
        status, verification = call(
            "POST", f"/api/runs/{run_id}/verify-reproducibility", {}, timeout=120
        )
        record(
            "reproducibility",
            status == 200 and verification.get("reproducible") is True,
            f"hash match={verification.get('reproducible') if isinstance(verification, dict) else status}",
        )

        status, evidence_body = call("GET", f"/api/runs/{run_id}/export?format=json&kind=evidence")
        evidence_ok = False
        if status == 200:
            evidence = (
                evidence_body if isinstance(evidence_body, dict) else json.loads(evidence_body)
            )
            evidence_ok = evidence.get("run", {}).get("run_id") == run_id
        record("json_export", evidence_ok, f"HTTP {status}")

        status, metrics_csv = call("GET", f"/api/runs/{run_id}/export?format=csv&kind=metrics")
        csv_ok = (
            status == 200
            and isinstance(metrics_csv, str)
            and "formula" in metrics_csv.splitlines()[0]
        )
        record("csv_export", csv_ok, f"HTTP {status}")

        status, events = call("GET", f"/api/runs/{run_id}/events")
        record(
            "event_timeline",
            status == 200 and "safety_events" in events,
            f"events={len(events.get('events', []))} safety={len(events.get('safety_events', []))}",
        )

    fault_runs = [
        run
        for run in completed
        if run["scenario_id"]
        in {
            "scn_emergency_stop",
            "scn_missing_sensor",
            "scn_sensor_dropout",
            "scn_road_boundary",
            "scn_unexpected_obstacle",
            "scn_pedestrian_crossing",
        }
    ]
    fault_rules: dict[str, list[str]] = {}
    for run in fault_runs:
        _, events = call("GET", f"/api/runs/{run['run_id']}/events")
        fault_rules[run["scenario_id"]] = sorted(
            {event["rule"] for event in events.get("safety_events", [])}
        )
    record(
        "fault_injection_events",
        any(fault_rules.values()),
        json.dumps(fault_rules, ensure_ascii=False),
    )

    status, start = call(
        "POST",
        "/api/simulator/start",
        {
            "scenario_id": "scn_urban_straight",
            "real_time": False,
            "seed": 31,
        },
    )
    live_ok = status == 200 and bool(start.get("session_id"))
    record(
        "live_start",
        live_ok,
        f"session={start.get('session_id') if isinstance(start, dict) else status}",
    )
    if live_ok:
        session_id = start["session_id"]
        deadline = time.time() + 10
        last = {}
        while time.time() < deadline:
            _, last = call("GET", "/api/simulator/status")
            if last.get("sim_time", 0) >= 0.5:
                break
            time.sleep(0.1)
        record(
            "live_telemetry",
            last.get("sim_time", 0) > 0 and last.get("frame") is not None,
            f"sim_time={last.get('sim_time')} tick={last.get('tick')}",
        )

        _, paused = call("POST", "/api/simulator/pause", {"session_id": session_id})
        record("live_pause", paused.get("status") == "paused", f"status={paused.get('status')}")
        _, resumed = call("POST", "/api/simulator/resume", {"session_id": session_id})
        record("live_resume", resumed.get("status") == "running", f"status={resumed.get('status')}")
        _, stopped = call("POST", "/api/simulator/stop", {"session_id": session_id})
        record(
            "live_stop",
            stopped.get("status") in ("stopped", "completed"),
            f"status={stopped.get('status')} done_reason={stopped.get('done_reason')}",
        )
        bad_status, _ = call("POST", "/api/simulator/pause", {"session_id": "sim_unknown"})
        record("session_isolation", bad_status == 404, f"unknown session HTTP {bad_status}")

    _, analytics = call("GET", "/api/analytics/overview")
    record(
        "analytics",
        analytics.get("totals", {}).get("runs", 0) > 0,
        f"runs={analytics.get('totals', {}).get('runs')} success_rate={analytics.get('success_rate_pct')}%",
    )

    passed = sum(1 for item in results if item["passed"])
    total = len(results)
    print(f"\nSUMMARY: {passed}/{total} checks passed")
    summary = {
        "base_url": BASE,
        "checked_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "checks_passed": passed,
        "checks_total": total,
        "checks": results,
        "scenario_runs": scenario_runs,
        "fault_rules": fault_rules,
        "health": health,
        "system": system,
        "analytics_totals": analytics.get("totals") if isinstance(analytics, dict) else None,
    }
    with open(SUMMARY_PATH, "w", encoding="utf-8") as handle:
        json.dump(summary, handle, indent=2)
    print(f"summary written to {SUMMARY_PATH}")
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
