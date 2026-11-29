# Statistical Benchmarking

## Purpose

A single successful run proves very little. The benchmark engine runs a scenario across
many seeds and summarises the distribution, so conclusions are tied to repeated,
reproducible observations instead of one lucky seed.

> Benchmarks measure behaviour **inside the synthetic world only**. They are never proof
> of real-world safety or of real-vehicle compatibility.

## What a benchmark records

Per scenario and per seed:

- outcome (`pass` / `fail`), success flag, run id and seed,
- route completion, collisions, red-light and lane violations, emergency stops,
- inference latency samples, simulation duration and distance,
- failure categories derived from failed checks and observed metrics.

Aggregated per metric:

| Statistic | Meaning |
| --- | --- |
| `mean` | arithmetic mean over seeds |
| `median` / `p50` | median |
| `std` | sample standard deviation |
| `min` / `max` | observed range |
| `p95` | 95th percentile (nearest-rank on sorted samples) |
| `ci95` | ±1.96 · std / √n (normal approximation, indicative only) |
| `n` | sample count |

The safety verdict per scenario is `clean`, `degraded` or `unsafe`, based on collisions,
red-light violations, lane violations and emergency-stop counts. The verdict is a
triaging signal, not a certification.

## Failure taxonomy

Failures are grouped into stable categories: `collision`, `red_light`, `lane_boundary`,
`aborted`, `timeout`, `stationary_stall`, `emergency_stop_hold`, `step_budget_exhausted`,
`other`, plus the name of any failed safety/simulation check (for example `sensor_failure`).
Counts per category make it obvious whether a change traded one failure mode for another.

## Running a benchmark

API:

```bash
curl -X POST http://127.0.0.1:8000/api/benchmarks/run \
  -H "Content-Type: application/json" \
  -d '{"scenario_ids": ["scn_highway", "scn_urban_straight"], "seeds": 30, "name": "v0.2 nightly"}'
```

| Field | Notes |
| --- | --- |
| `scenario_ids` | One or more scenario ids (required) |
| `seeds` | 10 (quick) or 30 (extended) |
| `seed_start` | Optional base seed; defaults to the scenario seed |
| `model_id` / `profile_id` | Optional overrides |
| `name` | Human-readable label stored with the result |
| `baseline_benchmark_id` | Optional; result includes the comparison |

Endpoints:

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/api/benchmarks/run` | Execute a multi-seed benchmark |
| GET | `/api/benchmarks` | List benchmarks, newest first |
| GET | `/api/benchmarks/{id}` | Detail with per-seed rows and distributions |
| POST | `/api/benchmarks/compare` | Compare current vs baseline |
| GET | `/api/benchmarks/{id}/export` | Download the full JSON result |

Dashboard: **Benchmarks** (`/benchmarks`) drives the same API — select scenarios, choose
10 or 30 seeds, run, inspect distributions and compare against a baseline.

## Reading the numbers honestly

- Seeding makes the local simulator deterministic; repeats with the same seed reproduce
  the same trajectory hash. Different seeds sample different actor timing and noise.
- `ci95` assumes roughly normal samples; with 10 seeds it is indicative only.
- A high success rate on 20 built-in scenarios does not generalise to other roads,
  other maps or real traffic.
- Compare benchmark runs produced by the same source version whenever possible. Evidence
  and run summaries record `source_version` (`app_version`, `git_commit`, `git_branch`,
  `git_dirty`) for that reason.

## Performance profiling

`scripts/profile_simulation.py` measures the wall-clock cost of the deterministic closed
loop (simulation + perception + prediction + planning + control + safety + evaluation):

```bash
backend/.venv/Scripts/python scripts/profile_simulation.py --scenario scn_highway --repeat 5
```

It reports ticks, simulated seconds, wall seconds, ticks/second and real-time factor,
and can emit JSON with `--json path/to/profile.json`. Treat it as a local sizing aid, not
a hardware benchmark or a real-world latency claim. Real-time pacing in a live session is
a presentation concern and never changes simulation results.