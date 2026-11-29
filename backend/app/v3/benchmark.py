"""Multi-seed V3 benchmark over the local simulator and LiDAR-only pipeline.

Benchmark runs are headless (no wall-clock pacing). They aggregate V3 perception
diagnostics next to the existing V2 evaluation metrics. Perception accuracy is
reported against simulator ground truth for evaluation only and is never fed back
into the detector.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

from backend.app.core.config import Settings
from backend.app.core.ids import new_id
from backend.app.simulator.runtime import Overrides, runtime_from_ids
from backend.app.v3.pipeline import SENSOR_LIMITATION_NOTE, V3PerceptionPipeline
from backend.app.v3.safety import SafetyMonitorV3

SCHEMA = "V3_BENCHMARK"
MAX_TICKS = 4000


def _summary(values: list[float]) -> dict:
    if not values:
        return {"n": 0, "mean": None, "min": None, "max": None}
    return {
        "n": len(values),
        "mean": round(sum(values) / len(values), 3),
        "min": round(min(values), 3),
        "max": round(max(values), 3),
    }


def _run_seed(
    scenario: dict,
    *,
    profile,
    profile_id: str,
    model_id: str,
    seed: int,
    run_id: str,
    max_ticks: int,
) -> dict:
    runtime = runtime_from_ids(
        scenario=scenario,
        profile_id=profile_id,
        model_id=model_id,
        overrides=Overrides(seed=seed),
        profile=profile,
    )
    runtime.set_ids(run_id, None)
    pipeline = V3PerceptionPipeline()
    safety = SafetyMonitorV3()
    frames = 0
    clusters_total = 0
    points_total = 0
    fused_total = 0
    precision_sum = 0.0
    recall_sum = 0.0
    error_sum = 0.0
    error_samples = 0
    safety_events = 0
    try:
        while not runtime.done and frames < max_ticks:
            frame = runtime.tick(telemetry_gap_s=runtime.sim.dt)
            frames += 1
            result = pipeline.process(frame, frame_id=frames, dt=runtime.sim.dt)
            evaluation = result["evaluation"]
            clusters_total += len(result["clusters"])
            points_total += len(result["points"])
            fused_total += result["fusion"]["status_counts"]["fused"]
            precision_sum += float(evaluation["precision"])
            recall_sum += float(evaluation["recall"])
            if evaluation["mean_error_m"] is not None:
                error_sum += float(evaluation["mean_error_m"])
                error_samples += 1
            verdict = safety.evaluate(
                sensor_health={"lidar": {"healthy": result["sensor_health"]["lidar"]["healthy"]}},
                sync_state=result["sync"]["state"],
                telemetry_gap_s=runtime.telemetry_gap_s,
                collisions=len(frame["collision"]),
                lane_violation=float(frame["lane_check"].get("overshoot", 0.0)) > 0.1,
            )
            safety_events += len(verdict["events"])
        if not runtime.done:
            runtime.done = True
            runtime.done_reason = "step_budget_exhausted"
        summary = runtime.finalize()
    except Exception as exc:  # noqa: BLE001 - one seed failure must not hide the rest
        return {
            "seed": seed,
            "run_id": run_id,
            "outcome": "error",
            "success": False,
            "error": str(exc),
        }

    metrics = summary.get("metrics", {})
    divisor = max(1, frames)
    return {
        "seed": seed,
        "run_id": run_id,
        "outcome": summary.get("outcome"),
        "success": bool(summary.get("success")),
        "done_reason": summary.get("done_reason"),
        "frames": frames,
        "route_completion_pct": metrics.get("route_completion_pct"),
        "collision_count": metrics.get("collision_count"),
        "lane_violation_count": metrics.get("lane_violation_count"),
        "red_light_violation_count": metrics.get("red_light_violation_count"),
        "emergency_stop_events": metrics.get("emergency_stop_events"),
        "inference_latency_ms": metrics.get("inference_latency_ms"),
        "v3": {
            "clusters_total": clusters_total,
            "clusters_mean": round(clusters_total / divisor, 3),
            "points_mean": round(points_total / divisor, 2),
            "fused_objects_total": fused_total,
            "precision_mean": round(precision_sum / divisor, 3),
            "recall_mean": round(recall_sum / divisor, 3),
            "mean_error_m": round(error_sum / error_samples, 3) if error_samples else None,
            "safety_events": safety_events,
            "sync_errors": len(pipeline.sync.errors()),
        },
    }


def _aggregate_scenario(scenario: dict, seed_results: list[dict]) -> dict:
    completed = [result for result in seed_results if result["outcome"] != "error"]
    passes = sum(1 for result in completed if result["success"])
    fails = len(completed) - passes
    metric_keys = (
        "route_completion_pct",
        "collision_count",
        "lane_violation_count",
        "red_light_violation_count",
        "emergency_stop_events",
        "inference_latency_ms",
    )
    metrics = {
        key: _summary(
            [
                float(result[key])
                for result in completed
                if result.get(key) is not None
            ]
        )
        for key in metric_keys
    }
    v3_keys = ("clusters_mean", "precision_mean", "recall_mean", "mean_error_m", "safety_events")
    perception = {
        key: _summary(
            [
                float(result["v3"][key])
                for result in completed
                if result.get("v3", {}).get(key) is not None
            ]
        )
        for key in v3_keys
    }
    return {
        "scenario_id": scenario["scenario_id"],
        "scenario_name": scenario["scenario_name"],
        "difficulty": scenario.get("difficulty"),
        "map_id": scenario.get("map_id"),
        "runs": len(seed_results),
        "passes": passes,
        "fails": fails,
        "errors": len(seed_results) - len(completed),
        "success_rate": round(100.0 * passes / max(1, len(completed)), 2),
        "metrics": metrics,
        "perception": perception,
        "seeds": seed_results,
    }


def run_v3_benchmark(
    *,
    settings: Settings,
    scenarios: list[dict],
    seeds: int,
    seed_start: int,
    model_id: str,
    profile_id: str | None = None,
    name: str | None = None,
    max_ticks: int = MAX_TICKS,
) -> dict:
    from simulation.local_simulator.profiles import load_profile

    benchmark_id = new_id("v3bench")
    created_at = datetime.now(UTC).isoformat()
    scenario_results = []
    for scenario in scenarios:
        resolved_profile_id = profile_id or scenario["vehicle_profile"]
        profile = load_profile(resolved_profile_id)
        seed_results = []
        for offset in range(seeds):
            seed = seed_start + offset
            run_id = f"{benchmark_id}_{scenario['scenario_id']}_s{seed}"
            seed_results.append(
                _run_seed(
                    scenario,
                    profile=profile,
                    profile_id=resolved_profile_id,
                    model_id=model_id,
                    seed=seed,
                    run_id=run_id,
                    max_ticks=max_ticks,
                )
            )
        scenario_results.append(_aggregate_scenario(scenario, seed_results))

    total_runs = sum(entry["runs"] for entry in scenario_results)
    total_passes = sum(entry["passes"] for entry in scenario_results)
    total_fails = sum(entry["fails"] for entry in scenario_results)
    total_errors = sum(entry["errors"] for entry in scenario_results)
    payload = {
        "benchmark_id": benchmark_id,
        "name": name or f"V3 benchmark {created_at[:19]}",
        "created_at": created_at,
        "status": "completed",
        "schema": SCHEMA,
        "config": {
            "scenario_ids": [scenario["scenario_id"] for scenario in scenarios],
            "seeds": seeds,
            "seed_start": seed_start,
            "model_id": model_id,
            "profile_id": profile_id,
            "source": "local_simulation",
            "sensor_mode": "lidar_only",
            "max_ticks": max_ticks,
        },
        "overall": {
            "scenarios": len(scenario_results),
            "runs": total_runs,
            "passes": total_passes,
            "fails": total_fails,
            "errors": total_errors,
            "success_rate": round(100.0 * total_passes / max(1, total_runs - total_errors), 2),
        },
        "scenarios": scenario_results,
        "limitations": [
            SENSOR_LIMITATION_NOTE,
            "No trained camera detector is bundled; camera fusion stays unavailable until "
            "a real camera source is connected.",
            "CARLA live execution is blocked on this host by the hardware gate.",
        ],
    }
    path = settings.reports_dir / "v3_benchmarks" / f"{benchmark_id}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    payload["path"] = str(path)
    return payload


def list_v3_benchmarks(settings: Settings, limit: int = 50) -> list[dict]:
    directory = settings.reports_dir / "v3_benchmarks"
    if not directory.is_dir():
        return []
    entries = []
    for path in sorted(directory.glob("*.json"), key=lambda item: item.stat().st_mtime, reverse=True):
        if len(entries) >= limit:
            break
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        entries.append(
            {
                "benchmark_id": payload.get("benchmark_id"),
                "name": payload.get("name"),
                "created_at": payload.get("created_at"),
                "status": payload.get("status"),
                "overall": payload.get("overall"),
                "scenario_count": len(payload.get("scenarios", [])),
                "path": str(path),
            }
        )
    return entries


def load_v3_benchmark(settings: Settings, benchmark_id: str) -> dict | None:
    path = settings.reports_dir / "v3_benchmarks" / f"{benchmark_id}.json"
    if not path.is_file():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    payload["path"] = str(path)
    return payload


def benchmark_file(settings: Settings, benchmark_id: str) -> Path | None:
    path = settings.reports_dir / "v3_benchmarks" / f"{benchmark_id}.json"
    return path if path.is_file() else None