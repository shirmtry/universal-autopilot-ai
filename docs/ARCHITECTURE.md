# Architecture

## Goals

Universal Autopilot AI is a research harness for autonomous-driving software in a
deterministic virtual world. Architecture decisions favour reproducibility, explicit safety
separation and honest evidence over visual fidelity or real-vehicle integration.

## Layers

```text
React dashboard
  └─ REST /api/* and WebSocket /ws/telemetry
FastAPI application
  ├─ api/            transport, validation, error envelopes
  ├─ services/       orchestration (live sessions, headless runs, evidence, status)
  ├─ storage/        SQLite WAL + repositories
  ├─ AI closed loop  perception → environment → prediction → planning → control
  ├─ safety/         independent monitor (raw state only)
  └─ evaluation/     metrics, checks, hashing
Local simulator
  └─ maps, lanes, actors, signals, weather, kinematics, collision checks
```

### Transport (`backend/app/api`)

Routers are split by domain and mounted under `/api`. Pydantic schemas define request and
response contracts. `backend/app/core/errors.py` converts `APIError`, validation failures and
unexpected exceptions into a stable JSON envelope:

```json
{ "error": { "code": "not_found", "message": "...", "details": {} } }
```

### Services

- `SimulationService` owns the single live session. A worker thread ticks the runtime at
  10 Hz (or as fast as possible when `real_time=false`), drains pending events to storage,
  broadcasts frames and finalizes the run.
- `run_service` executes headless and batch runs, persists summaries, builds evidence,
  exports files and verifies reproducibility.
- `evidence` writes `evidence.json`, `metrics.csv` and `events.csv` and registers a test report.
- `system_service` aggregates runtime, resource, simulator and analytics information.

Session isolation: every pause/resume/stop/reset call must present the active session id.
Unknown ids return `404`; a second concurrent session is rejected with `409`.

### Storage

SQLite is the default and only required store. `Database` enables WAL, uses an `RLock`,
applies an idempotent schema and seeds built-in profiles, scenarios, AI models and settings
on startup with UPSERT semantics. The repository layer isolates SQL from services; swapping
in PostgreSQL means reimplementing `Database` behind the same repository functions.

Tables: `simulation_sessions`, `vehicle_profiles`, `scenarios`, `simulation_runs`,
`simulation_events`, `safety_events`, `performance_metrics`, `ai_models`, `model_versions`,
`sensor_records`, `test_reports`, `benchmarks`, `settings`.

Schema changes are managed by Alembic (`backend/migrations/`) and applied automatically at
start-up. A legacy V1 database is stamped at the matching revision and upgraded in place
after a WAL-safe backup. SQLite is the default; setting `UAA_DATABASE_URL` to a PostgreSQL
DSN switches to `PostgresDatabase` behind the same repository functions. See
[DATABASE.md](DATABASE.md) and [MIGRATION_V2.md](MIGRATION_V2.md).

Large binary media (video, rosbags, sensor dumps) are deliberately not stored in the
database.

### Simulation runtime

`backend/app/simulator/runtime.py` executes one tick:

1. snapshot raw simulator state,
2. perception and environment snapshot,
3. trajectory prediction,
4. planning,
5. control,
6. world step (physics + collisions + lane check),
7. safety evaluation on the **post-step** state,
8. evaluator observation,
9. canonical telemetry hash update,
10. frame construction and done checks.

The done conditions are route completion, time limit, a stationary timeout (excluding
legitimate red-light queues), and an emergency-stop hold.

### Control loop guarantees

- Deterministic: same scenario + seed + overrides produce the same telemetry hash.
- Bounded: steering angle/rate, acceleration, deceleration, speed and lateral acceleration are
  clamped by the virtual profile; friction scales braking and lateral limits.
- Observable: every frame carries perception, prediction, planning, control, safety,
  environment and latency data for the dashboard.

## Frontend

React 18 + TypeScript + Vite. No UI or chart library is used; charts and the simulation
viewport are custom SVG/canvas components. A single `TelemetryProvider` opens one WebSocket
connection, falls back to polling, and shares state with all routes. The i18n provider stores
the language preference in `localStorage`. Every displayed value comes from the API.

## Extension points

- New simulator backend: implement an adapter exposing detection plus (in future) a runtime
  compatible with the same snapshot contract. CARLA/SUMO adapters currently only detect.
- New perception model: implement the `CVModelInterface` contract and register it in
  `ai/model_registry/registry.json`.
- New metrics: add a definition to `backend/app/evaluation/metrics.py` and record it in the
  evaluator; never emit a metric without a definition.
- New storage backend: implement the same `execute`/`executemany`/`fetchall`/`fetchone`/
  `scalar`/`close` surface and return it from `create_database`. PostgreSQL already uses
  this path; repositories are backend-agnostic.
- New evidence fields: extend `EVIDENCE_REQUIRED` in `evidence_integrity.py`; the manifest
  and verification API will fail closed until the document matches the schema.

## Failure modes and handling

| Failure | Behaviour |
| --- | --- |
| Unknown scenario/profile/map | `404` / validation error, no partial run |
| Invalid overrides | `400` before the runtime starts |
| Simulation exception | Run marked `failed`, error persisted, API returns `500` |
| WebSocket client breaks | Connection dropped; server continues |
| Sensor degradation | Perception marked degraded; safety may request emergency stop |
| Missing telemetry | Safety monitor latches an emergency stop |
| Second live session | `409` conflict with the active session id |