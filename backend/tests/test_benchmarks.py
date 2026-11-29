"""Multi-seed benchmark statistics, failure taxonomy and API surface."""

from __future__ import annotations

from backend.app.services.benchmark_service import (
    BENCHMARK_METRICS,
    failure_categories,
    percentile,
    summarize,
)


def test_percentile_and_summary_are_statistically_explicit():
    values = [1.0, 2.0, 3.0, 4.0, 5.0]
    assert percentile(values, 50) == 3.0
    assert percentile(values, 95) == 4.8
    stats = summarize(values)
    assert stats["n"] == 5
    assert stats["mean"] == 3.0
    assert stats["median"] == 3.0
    assert stats["min"] == 1.0
    assert stats["max"] == 5.0
    assert stats["p50"] == 3.0
    assert stats["p95"] == 4.8
    assert stats["std"] > 0
    assert stats["ci95"] > 0


def test_summarize_ignores_missing_values():
    stats = summarize([1.0, None, 3.0, float("nan")])
    assert stats["n"] == 2
    assert stats["mean"] == 2.0


def test_failure_categories_from_checks_and_metrics():
    summary = {
        "success": False,
        "outcome": "fail",
        "done_reason": "time_limit",
        "checks": [
            {"property": "max_collisions", "pass": False},
            {"property": "min_route_completion_pct", "pass": False},
        ],
        "metrics": {"collision_count": 1.0, "red_light_violation_count": 0.0},
    }
    categories = failure_categories(summary)
    assert {"collision", "route_incomplete", "timeout"} <= set(categories)


def test_benchmark_run_and_statistics(app_client):
    client, _, _ = app_client
    response = client.post(
        "/api/benchmarks/run",
        json={"scenario_ids": ["scn_urban_straight"], "seeds": 2, "name": "unit bench"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["benchmark_id"].startswith("bench_")
    assert body["overall"]["runs"] == 2
    assert body["overall"]["scenarios"] == 1
    assert "score" not in body["overall"]
    assert body["overall"]["safety"]["verdict"] in {"clean", "degraded", "unsafe"}
    scenario = body["scenarios"][0]
    assert scenario["run_count"] == 2
    assert len(scenario["seed_results"]) == 2
    assert set(BENCHMARK_METRICS) <= set(scenario["metrics"])
    for name in BENCHMARK_METRICS:
        stats = scenario["metrics"][name]
        assert set(stats) == {"n", "mean", "median", "std", "min", "max", "p50", "p95", "ci95"}
    assert body["config"]["source_version"]["app_version"] == "0.2.0"

    listed = client.get("/api/benchmarks").json()
    assert any(item["benchmark_id"] == body["benchmark_id"] for item in listed)

    detail = client.get(f"/api/benchmarks/{body['benchmark_id']}").json()
    assert detail["benchmark_id"] == body["benchmark_id"]
    assert detail["status"] == "completed"

    exported = client.get(f"/api/benchmarks/{body['benchmark_id']}/export")
    assert exported.status_code == 200
    assert exported.headers["content-type"].startswith("application/json")


def test_benchmark_baseline_comparison(app_client):
    client, _, _ = app_client
    baseline = client.post(
        "/api/benchmarks/run",
        json={"scenario_ids": ["scn_urban_straight"], "seeds": 2, "name": "baseline"},
    ).json()
    current = client.post(
        "/api/benchmarks/run",
        json={
            "scenario_ids": ["scn_urban_straight"],
            "seeds": 2,
            "name": "current",
            "baseline_benchmark_id": baseline["benchmark_id"],
        },
    ).json()
    assert "baseline_comparison" in current
    comparison = current["baseline_comparison"]
    assert comparison["baseline_benchmark_id"] == baseline["benchmark_id"]
    assert comparison["scenarios"][0]["success_rate_delta"] == 0.0

    response = client.post(
        "/api/benchmarks/compare",
        json={
            "current_id": current["benchmark_id"],
            "baseline_id": baseline["benchmark_id"],
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert "scenarios" in body
    assert isinstance(body["regressions"], list)


def test_benchmark_rejects_out_of_range_seeds(app_client):
    client, _, _ = app_client
    for seeds in (0, 31):
        response = client.post(
            "/api/benchmarks/run",
            json={"scenario_ids": ["scn_urban_straight"], "seeds": seeds},
        )
        assert response.status_code in (400, 422)


def test_benchmark_rejects_unknown_scenario(app_client):
    client, _, _ = app_client
    response = client.post(
        "/api/benchmarks/run",
        json={"scenario_ids": ["scn_does_not_exist"], "seeds": 1},
    )
    assert response.status_code == 400
