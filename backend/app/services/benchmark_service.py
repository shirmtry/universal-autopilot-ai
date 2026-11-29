"""Multi-seed statistical benchmarking.

Design rules:
- No composite/weighted score is produced. Safety outcomes (collisions,
  red-light violations, lane violations, emergency stops) are always surfaced
  as explicit counts so they can never be averaged away.
- Every aggregate reports n, mean, median, std, min, max, P50, P95 and a 95%
  confidence interval so a single lucky run cannot masquerade as robustness.
"""

from __future__ import annotations

import math
import statistics

from backend.app.core.config import Settings
from backend.app.core.errors import bad_request
from backend.app.core.ids import new_id, now_iso
from backend.app.core.version import source_version
from backend.app.models.registry import DEFAULT_RUN_MODEL
from backend.app.services.run_service import execute_run
from backend.app.simulator.runtime import Overrides
from backend.app.storage import repositories as repo
from backend.app.storage.database import Database

BENCHMARK_VERSION = "1.0"
QUICK_SEEDS = 10
EXTENDED_SEEDS = 30
MAX_SEEDS = 30

BENCHMARK_METRICS = (
    "route_completion_pct",
    "collision_count",
    "collision_rate_per_km",
    "lane_violation_count",
    "red_light_violation_count",
    "unsafe_interaction_events",
    "emergency_stop_events",
    "average_speed_kmh",
    "simulation_duration_s",
    "inference_latency_ms",
    "inference_latency_p95_ms",
    "sensor_availability_pct",
)

CHECK_CATEGORIES = {
    "max_collisions": "collision",
    "max_lane_violations": "lane_boundary",
    "min_route_completion_pct": "route_incomplete",
    "max_red_light_violations": "red_light",
    "max_emergency_stops": "emergency_stop_excess",
    "min_emergency_stops": "emergency_stop_missing",
    "max_unsafe_interactions": "unsafe_interaction",
}


def percentile(values: list[float], q: float) -> float | None:
    """Linear-interpolation percentile (q in [0, 100])."""
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    rank = (len(ordered) - 1) * q / 100.0
    low = math.floor(rank)
    high = math.ceil(rank)
    if low == high:
        return ordered[low]
    frac = rank - low
    return ordered[low] + (ordered[high] - ordered[low]) * frac


def summarize(values: list[float | None]) -> dict:
    clean = [
        float(v)
        for v in values
        if v is not None and isinstance(v, (int, float)) and math.isfinite(float(v))
    ]
    if not clean:
        return {
            "n": 0,
            "mean": None,
            "median": None,
            "std": None,
            "min": None,
            "max": None,
            "p50": None,
            "p95": None,
            "ci95": None,
        }
    mean = statistics.fmean(clean)
    std = statistics.stdev(clean) if len(clean) > 1 else 0.0
    ci95 = 1.96 * std / math.sqrt(len(clean)) if len(clean) > 1 else 0.0
    return {
        "n": len(clean),
        "mean": round(mean, 4),
        "median": round(statistics.median(clean), 4),
        "std": round(std, 4),
        "min": round(min(clean), 4),
        "max": round(max(clean), 4),
        "p50": round(percentile(clean, 50) or 0.0, 4),
        "p95": round(percentile(clean, 95) or 0.0, 4),
        "ci95": round(ci95, 4),
    }


def failure_categories(summary: dict) -> list[str]:
    categories: set[str] = set()
    for check in summary.get("checks", []):
        if not check.get("pass"):
            prop = check.get("property", "unknown")
            categories.add(CHECK_CATEGORIES.get(prop, prop))
    metrics = summary.get("metrics", {}) or {}
    if float(metrics.get("collision_count") or 0.0) > 0:
        categories.add("collision")
    if float(metrics.get("red_light_violation_count") or 0.0) > 0:
        categories.add("red_light")
    if float(metrics.get("lane_violation_count") or 0.0) > 0:
        categories.add("lane_boundary")
    if summary.get("outcome") == "aborted":
        categories.add("aborted")
    reason = summary.get("done_reason")
    if reason == "time_limit" and not summary.get("success"):
        categories.add("timeout")
    elif reason == "stationary_timeout":
        categories.add("stationary_stall")
    elif reason == "emergency_stop_hold":
        categories.add("emergency_stop_hold")
    elif reason == "step_budget_exhausted":
        categories.add("step_budget_exhausted")
    if not summary.get("success") and summary.get("outcome") != "aborted" and not categories:
        categories.add("other")
    return sorted(categories)


def _safety_verdict(collisions: float, red_light: float, lane: float, emergency: float) -> str:
    if collisions > 0 or red_light > 0:
        return "unsafe"
    if lane > 0 or emergency > 0:
        return "degraded"
    return "clean"


def _aggregate_scenario(scenario: dict, seed_results: list[dict], summaries: list[dict]) -> dict:
    passes = sum(1 for s in summaries if s.get("success") and s.get("outcome") == "pass")
    aborted = sum(1 for s in summaries if s.get("outcome") == "aborted")
    fails = len(summaries) - passes - aborted
    metric_stats = {
        name: summarize([(s.get("metrics") or {}).get(name) for s in summaries])
        for name in BENCHMARK_METRICS
    }
    category_counts: dict[str, int] = {}
    for summary in summaries:
        for category in failure_categories(summary):
            category_counts[category] = category_counts.get(category, 0) + 1
    totals = {
        "collisions": int(
            sum(float((s.get("metrics") or {}).get("collision_count") or 0) for s in summaries)
        ),
        "red_light_violations": int(
            sum(
                float((s.get("metrics") or {}).get("red_light_violation_count") or 0)
                for s in summaries
            )
        ),
        "lane_violations": int(
            sum(float((s.get("metrics") or {}).get("lane_violation_count") or 0) for s in summaries)
        ),
        "emergency_stops": int(
            sum(
                float((s.get("metrics") or {}).get("emergency_stop_events") or 0) for s in summaries
            )
        ),
    }
    return {
        "scenario_id": scenario["scenario_id"],
        "scenario_name": scenario["scenario_name"],
        "difficulty": scenario.get("difficulty"),
        "map_id": scenario.get("map_id"),
        "profile_ids": sorted({s.get("profile_id") for s in summaries if s.get("profile_id")}),
        "model_id": summaries[0].get("model_id") if summaries else None,
        "run_count": len(summaries),
        "passes": passes,
        "fails": fails,
        "aborted": aborted,
        "success_rate": round(passes / max(len(summaries), 1), 4),
        "metrics": metric_stats,
        "failure_categories": category_counts,
        "safety": {
            **totals,
            "verdict": _safety_verdict(
                totals["collisions"],
                totals["red_light_violations"],
                totals["lane_violations"],
                totals["emergency_stops"],
            ),
        },
        "seed_results": seed_results,
    }


def _aggregate_overall(scenario_results: list[dict]) -> dict:
    runs = sum(item["run_count"] for item in scenario_results)
    passes = sum(item["passes"] for item in scenario_results)
    aborted = sum(item["aborted"] for item in scenario_results)
    fails = sum(item["fails"] for item in scenario_results)
    categories: dict[str, int] = {}
    for item in scenario_results:
        for category, count in item["failure_categories"].items():
            categories[category] = categories.get(category, 0) + count
    totals = {
        key: sum(item["safety"][key] for item in scenario_results)
        for key in ("collisions", "red_light_violations", "lane_violations", "emergency_stops")
    }
    return {
        "scenarios": len(scenario_results),
        "runs": runs,
        "passes": passes,
        "fails": fails,
        "aborted": aborted,
        "success_rate": round(passes / max(runs, 1), 4),
        "failure_categories": categories,
        "safety": {
            **totals,
            "verdict": _safety_verdict(
                totals["collisions"],
                totals["red_light_violations"],
                totals["lane_violations"],
                totals["emergency_stops"],
            ),
        },
    }


def compare_benchmarks(current: dict, baseline: dict) -> dict:
    """Compare two benchmark result payloads metric-by-metric (no blended score)."""
    baseline_index = {item["scenario_id"]: item for item in baseline.get("scenarios", [])}
    comparisons = []
    regressions = []
    improvements = []
    for item in current.get("scenarios", []):
        base = baseline_index.get(item["scenario_id"])
        if not base:
            continue
        success_delta = round(item["success_rate"] - base["success_rate"], 4)
        metric_deltas = {}
        for name, stats in item["metrics"].items():
            base_stats = base["metrics"].get(name, {})
            if stats.get("mean") is None or base_stats.get("mean") is None:
                continue
            metric_deltas[name] = round(stats["mean"] - base_stats["mean"], 4)
        safety_deltas = {
            key: item["safety"][key] - base["safety"][key]
            for key in ("collisions", "red_light_violations", "lane_violations", "emergency_stops")
        }
        entry = {
            "scenario_id": item["scenario_id"],
            "scenario_name": item["scenario_name"],
            "success_rate_delta": success_delta,
            "safety_deltas": safety_deltas,
            "metric_mean_deltas": metric_deltas,
        }
        comparisons.append(entry)
        if (
            success_delta < 0
            or safety_deltas["collisions"] > 0
            or safety_deltas["red_light_violations"] > 0
        ):
            regressions.append(entry)
        elif success_delta > 0 or sum(safety_deltas.values()) < 0:
            improvements.append(entry)
    return {
        "current_benchmark_id": current.get("benchmark_id"),
        "baseline_benchmark_id": baseline.get("benchmark_id"),
        "scenarios": comparisons,
        "regressions": [entry["scenario_id"] for entry in regressions],
        "improvements": [entry["scenario_id"] for entry in improvements],
    }


def run_benchmark(
    db: Database,
    settings: Settings,
    *,
    scenario_ids: list[str] | None = None,
    seeds: int = QUICK_SEEDS,
    seed_start: int = 0,
    model_id: str = DEFAULT_RUN_MODEL,
    profile_id: str | None = None,
    name: str | None = None,
    baseline_benchmark_id: str | None = None,
) -> dict:
    if not 1 <= seeds <= MAX_SEEDS:
        raise bad_request(f"seeds must be within [1, {MAX_SEEDS}]")
    if seed_start < 0 or seed_start + seeds - 1 > 2**31 - 1:
        raise bad_request("seed range is out of bounds")

    summaries = repo.list_scenario_summaries(db)
    available = {item["scenario_id"]: item for item in summaries}
    selected_ids = scenario_ids or [item["scenario_id"] for item in summaries]
    unknown = [scenario_id for scenario_id in selected_ids if scenario_id not in available]
    if unknown:
        raise bad_request(f"unknown scenario_ids: {', '.join(unknown)}")
    if baseline_benchmark_id:
        repo.get_benchmark(db, baseline_benchmark_id)

    benchmark_id = new_id("bench")
    created_at = now_iso()
    config = {
        "scenario_ids": selected_ids,
        "seeds": seeds,
        "seed_range": [seed_start, seed_start + seeds - 1],
        "model_id": model_id,
        "profile_id": profile_id,
        "baseline_benchmark_id": baseline_benchmark_id,
        "benchmark_version": BENCHMARK_VERSION,
        "source_version": source_version(),
        "safety_boundary": "Simulation-only benchmark. No real vehicle interfaces were used.",
    }
    repo.create_benchmark(
        db,
        {
            "id": benchmark_id,
            "name": name or f"Benchmark {created_at}",
            "created_at": created_at,
            "status": "running",
            "config": config,
            "results": {},
        },
    )

    scenario_results = []
    for scenario_id in selected_ids:
        spec = repo.get_scenario_spec(db, scenario_id)
        seed_results = []
        run_summaries = []
        for seed in range(seed_start, seed_start + seeds):
            result = execute_run(
                db,
                settings,
                scenario=spec,
                profile_id=profile_id or spec["vehicle_profile"],
                overrides=Overrides(seed=seed),
                model_id=model_id,
            )
            summary = result["summary"]
            run_summaries.append(summary)
            seed_results.append(
                {
                    "seed": seed,
                    "run_id": result["run_id"],
                    "outcome": summary.get("outcome"),
                    "success": bool(summary.get("success")),
                    "done_reason": summary.get("done_reason"),
                    "collision_count": (summary.get("metrics") or {}).get("collision_count"),
                    "red_light_violation_count": (summary.get("metrics") or {}).get(
                        "red_light_violation_count"
                    ),
                    "route_completion_pct": (summary.get("metrics") or {}).get(
                        "route_completion_pct"
                    ),
                    "failed_checks": [
                        check.get("property")
                        for check in summary.get("checks", [])
                        if not check.get("pass")
                    ],
                    "failure_categories": failure_categories(summary),
                }
            )
        scenario_results.append(
            _aggregate_scenario(available[scenario_id], seed_results, run_summaries)
        )

    results = {
        "benchmark_id": benchmark_id,
        "name": name or f"Benchmark {created_at}",
        "created_at": created_at,
        "benchmark_version": BENCHMARK_VERSION,
        "config": config,
        "overall": _aggregate_overall(scenario_results),
        "scenarios": scenario_results,
        "notes": [
            "No composite score is reported; safety counts are kept explicit.",
            "P95 and CI95 require more than one seed; single-seed runs report 0 intervals.",
        ],
    }
    if baseline_benchmark_id:
        baseline = repo.get_benchmark(db, baseline_benchmark_id)
        results["baseline_comparison"] = compare_benchmarks(results, baseline.get("results", {}))

    repo.finish_benchmark(db, benchmark_id, "completed", results)
    return results
