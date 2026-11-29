# V3 multi-seed benchmark

V3 benchmarks run headless (`real_time=false`) across several seeds and aggregate
outcome, driving metrics and perception metrics per scenario. Schema: `V3_BENCHMARK`.

## API

```
POST /api/v3/benchmarks/run
{
  "scenario_ids": ["scn_v3_multi_actor_tracking", "scn_v3_lidar_dropout"],
  "seeds": 3,
  "seed_start": 0,
  "model_id": "model_stack_baseline_v1",  # optional, must be registered
  "profile_id": null,                 # default: scenario's vehicle profile
  "name": "v3 nightly"
}
```

Limits: 1–10 scenarios, 1–10 seeds. The response contains `benchmark_id`, `overall`,
per-scenario aggregates and the individual seed results.

- `GET /api/v3/benchmarks?limit=50` lists stored reports.
- `GET /api/v3/benchmarks/{benchmark_id}` returns one full report.
- Reports are written to `reports/v3_benchmarks/{benchmark_id}.json` (or under
  `UAA_REPORTS_DIR`).

## Report shape

```
{
  "benchmark_id": "v3bench_...",
  "name": "...",
  "created_at": "...",
  "status": "completed",
  "schema": "V3_BENCHMARK",
  "config": {scenario_ids, seeds, seed_start, model_id, profile_id,
             source: "local_simulation", sensor_mode: "lidar_only", max_ticks},
  "overall": {scenarios, runs, passes, fails, errors, success_rate},
  "scenarios": [{
    scenario_id, scenario_name, difficulty, map_id,
    runs, passes, fails, errors, success_rate,
    metrics: {route_completion_pct, collision_count, lane_violation_count,
              red_light_violation_count, emergency_stop_events, inference_latency_ms},
    perception: {clusters_mean, precision_mean, recall_mean, mean_error_m, safety_events},
    seeds: [...]
  }],
  "limitations": [...]
}
```

Each metric entry is a compact distribution summary: `{n, mean, min, max}` (the V2
benchmark engine offers richer p95/CI95 statistics; V3 uses this smaller aggregate).
`errors` counts runs that raised; they are excluded from the success-rate denominator
rather than counted as passes.

## Metrics definitions

- **route_completion_pct** — progress along the scenario route when the run ends.
- **collision_count**, **lane_violation_count**, **red_light_violation_count** — simulator
  events; these are simulated outcomes, not road-safety guarantees.
- **emergency_stop_events** — latched emergency stops from the independent monitor.
- **inference_latency_ms** — perception pipeline wall time per tick on CPU.
- **precision_mean / recall_mean / mean_error_m** — cluster-vs-ground-truth evaluation.
  Ground truth is used for scoring only; it is never detector input.
- **clusters_mean** — average LiDAR clusters per frame (DEMONSTRATION baseline).
- **safety_events** — safety-monitor events recorded during the run.

## Running it

From the dashboard, the existing Benchmarks page uses the V2 API; the V3 benchmark is
available through `/api/v3/benchmarks/*` and can be driven with `curl` or the API docs
(`/docs`). For a local check:

```bash
curl -s -X POST http://127.0.0.1:8000/api/v3/benchmarks/run \
  -H "Content-Type: application/json" \
  -d '{"scenario_ids":["scn_v3_multi_actor_tracking"],"seeds":2,"seed_start":0}'
```

All runs are simulation-only and labelled `local_simulation` / `lidar_only`. Camera
fusion is unavailable, so no benchmark claims camera perception results.