# API Reference

Base URL: `http://127.0.0.1:8000/api`
Interactive documentation: `http://127.0.0.1:8000/docs`
WebSocket: `ws://127.0.0.1:8000/ws/telemetry`

## Conventions

- JSON in, JSON out; request and response models are typed with Pydantic.
- Machines read `snake_case` fields; timestamps are ISO-8601 with timezone.
- Errors use one envelope:

```json
{ "error": { "code": "validation_error", "message": "...", "details": [...] } }
```

| Status | Code | Meaning |
| --- | --- | --- |
| 400 | `bad_request` | Invalid override or malformed control request |
| 404 | `not_found` | Unknown run, scenario, profile, map or session |
| 409 | `conflict` | Second live session, wrong session state |
| 422 | `validation_error` | Request schema failure |
| 500 | `internal_error` | Unexpected server error (persisted for runs) |

## Health and system

| Method | Path | Notes |
| --- | --- | --- |
| GET | `/health` | `status`, `database`, `active_session_id`, `websocket_clients`, `safety_boundary` |
| GET | `/system/status` | backend, database counts, session, simulators, resources, safety boundary |
| GET | `/simulators` | `local`, `carla`, `sumo`, `ros2` with `available` and `real_vehicle_control=false` |
| GET | `/maps` | map metadata |
| GET | `/simulator/world?map_id=` | lane polylines, signals, crosswalks, signs, bounds |
| GET | `/simulator/status` | idle or active session with latest frame |

## Live simulation

Start body (`SimulationStartRequest`):

```json
{
  "scenario_id": "scn_urban_straight",
  "profile_id": "veh_sedan",
  "model_id": "model_stack_baseline_v1",
  "seed": 42,
  "perception_mode": "ground_truth",
  "time_limit": 60,
  "ego_speed_kmh": 30,
  "weather": { "condition": "rain", "visibility": 0.6, "friction": 0.7 },
  "real_time": true
}
```

| Method | Path | Notes |
| --- | --- | --- |
| POST | `/simulator/start` | Returns `session_id`, status and configuration |
| POST | `/simulator/pause` | Body `{ "session_id": "sim_..." }` |
| POST | `/simulator/resume` | Same body |
| POST | `/simulator/stop` | Stops and persists the run |
| POST | `/simulator/reset` | Stop + restart with the same configuration |

Control calls for any other session id return `404`. Starting while a session is running or
paused returns `409` with the active session id.

### WebSocket

On connect the server sends `{ "type": "session", ...status }`. Sending `status` or `ping`
returns a fresh session payload. Live frames use `type: "telemetry"` and include:

`run_id`, `session_id`, `scenario_id`, `map_id`, `bounds`, `sim_time`, `tick`, `seed`,
`weather`, `ego`, `actors`, `signals`, `sensor_health`, `route_line`, `perception`,
`prediction`, `planning`, `control`, `safety`, `collision`, `lane_check`, `environment`,
`scripted_events`, `ai_latency_ms`.

## Vehicles

| Method | Path | Notes |
| --- | --- | --- |
| GET | `/vehicles` | Built-in and custom virtual profiles |
| GET | `/vehicles/{id}` | One profile |
| POST | `/vehicles` | Create a custom profile (validated) |
| PUT | `/vehicles/{id}` | Update a custom profile |
| DELETE | `/vehicles/{id}` | Delete a custom profile |

Built-in profiles are seeded with `is_builtin=true` and cannot be overwritten by the API.
All profiles expose `simulated=true`.

## Scenarios

| Method | Path | Notes |
| --- | --- | --- |
| GET | `/scenarios` | Summaries of the 20 built-ins and any custom scenarios |
| GET | `/scenarios/{id}` | Full specification |
| POST | `/scenarios` | Create a custom scenario (validated) |
| POST | `/scenarios/{id}/run` | Headless run (`RunScenarioRequest` overrides) |
| POST | `/scenarios/batch-run` | `scenario_ids`, `repeats` (1–10), optional `seed_start`, `profile_id`, `perception_mode` |

Headless run response:

```json
{
  "run_id": "run_...",
  "outcome": "pass",
  "success": true,
  "done_reason": "route_complete",
  "metrics": { "collision_count": 0, "...": "..." },
  "checks": [ { "name": "...", "pass": true, "actual": 0, "limit": 0 } ],
  "evidence": { "report_id": "report_...", "files": ["..."] }
}
```

## Runs, evidence and reports

| Method | Path | Notes |
| --- | --- | --- |
| GET | `/runs?limit=&scenario_id=` | Run history |
| GET | `/runs/{run_id}` | Detail including summary |
| GET | `/runs/{run_id}/metrics` | Metric values, definitions and checks |
| GET | `/runs/{run_id}/events?limit=` | Simulation and safety timelines |
| POST | `/runs/{run_id}/verify-reproducibility` | Reruns and compares telemetry hashes |
| GET | `/runs/{run_id}/verify-evidence` | Recomputes manifest/file SHA-256 and validates the evidence schema |
| GET | `/runs/{run_id}/export?format=json\|csv&kind=evidence\|metrics\|events` | Download |
| GET | `/reports` | Registered evidence packages |
| GET | `/reports/{run_id}/file/{filename}` | Serve a generated file |
| GET | `/metrics/definitions` | Catalogue with formula, unit, period, source, validity |

Reproducibility requires a completed run; other statuses return `409`. Evidence verification
returns `valid`, `manifest_ok`, per-file expected/actual digests and `schema_errors`; it
creates the package first if it is missing.

## Benchmarks

| Method | Path | Notes |
| --- | --- | --- |
| POST | `/benchmarks/run` | `scenario_ids`, `seeds` (10/30), optional `seed_start`, `model_id`, `profile_id`, `name`, `baseline_benchmark_id` |
| GET | `/benchmarks?limit=` | Newest first, with overall summary |
| GET | `/benchmarks/{id}` | Per-scenario distributions and per-seed rows |
| POST | `/benchmarks/compare` | `current_id` vs `baseline_id` deltas |
| GET | `/benchmarks/{id}/export` | Full JSON download |

A benchmark response reports per-metric `mean`, `median`, `std`, `min`, `max`, `p50`,
`p95`, `ci95` and `n`, plus safety verdicts and failure categories. It deliberately
reports **no composite score**. Methodology: [BENCHMARKING.md](BENCHMARKING.md).

## Models, analytics and settings

| Method | Path | Notes |
| --- | --- | --- |
| GET | `/models` | Registry with honest validation status |
| GET | `/analytics/overview` | Totals, pass rate, averages, per-scenario and safety aggregates |
| GET | `/settings` | Values plus metadata |
| PUT | `/settings` | Update simulator, language and JSON configuration blocks |

## Examples

```bash
curl http://127.0.0.1:8000/api/health

curl -X POST http://127.0.0.1:8000/api/scenarios/scn_emergency_stop/run \
  -H 'Content-Type: application/json' \
  -d '{"seed": 7}'

curl -X POST http://127.0.0.1:8000/api/runs/<run_id>/verify-reproducibility

curl http://127.0.0.1:8000/api/runs/<run_id>/verify-evidence

curl -X POST http://127.0.0.1:8000/api/benchmarks/run \
  -H 'Content-Type: application/json' \
  -d '{"scenario_ids": ["scn_highway"], "seeds": 10}'

curl -OJ http://127.0.0.1:8000/api/runs/<run_id>/export?format=csv\&kind=metrics
```