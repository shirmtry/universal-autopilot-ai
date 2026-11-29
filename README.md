# Universal Autopilot AI

**Simulation-first autonomous-driving research platform.**

Universal Autopilot AI runs a deterministic, pure-Python 2D driving simulator behind a
FastAPI service and a React operations dashboard. It exists to study perception,
prediction, planning, control, safety monitoring and evaluation in a controlled virtual
world — with every result explicitly labelled as simulation evidence.

> [!CAUTION]
> **Simulation-only safety boundary.** This project cannot connect to, command or validate
> real vehicles. It never writes to CAN, OBD-II, ECUs or automotive control networks, and it
> contains no real-road deployment path. Simulator metrics are not proof of real-world
> safety, and the platform is not compatible with any specific real vehicle.

- Git author / maintainer: **HUYTKING**
- Repository: `universal-autopilot-ai`
- License: MIT (see [LICENSE](LICENSE))
- Default branch: `main`

---

## Contents

1. [What works](#what-works)
2. [V3: 3D simulation, sensors and fusion](#v3-3d-simulation-sensors-and-fusion)
3. [V3.1: CARLA live validation](#v31-carla-live-validation)
4. [Quick start](#quick-start)
5. [Architecture](#architecture)
6. [Simulation module](#simulation-module)
7. [AI pipeline](#ai-pipeline)
8. [Safety monitor](#safety-monitor)
9. [Scenario library](#scenario-library)
10. [Vehicle profiles](#vehicle-profiles)
11. [Evaluation and evidence](#evaluation-and-evidence)
12. [REST and WebSocket API](#rest-and-websocket-api)
13. [Dashboard](#dashboard)
14. [Testing](#testing)
15. [Configuration](#configuration)
16. [Repository layout](#repository-layout)
17. [Safety statement](#safety-statement)

---

## What works

- Deterministic local simulator: roads, lanes, intersections, roundabout, traffic,
  pedestrians, obstacles, traffic lights, weather and sensor degradation.
- 10 virtual vehicle profiles with a dashboard editor and validated specifications.
- 23 required scenarios across easy / medium / hard difficulty (20 V2 baseline plus 3 V3
  sensor, tracking and safety scenarios).
- Perception (ground-truth and explicitly labelled demo mode), multi-object tracking,
  trajectory prediction with uncertainty, rule-based planning, PID + pure-pursuit control.
- An **independent** safety monitor that consumes raw simulator state, not planner
  self-reports, and can force an emergency simulation stop.
- Headless and live runs, batch runs, fixed-seed reproducibility checks, SHA-256
  telemetry hashing.
- Evidence package per run: `evidence.json`, `metrics.csv`, `events.csv`, plus a
  `manifest.json` with per-file SHA-256 checksums, JSON-schema validation and an
  integrity-verification endpoint.
- Multi-seed statistical benchmarks (10 or 30 seeds) with distributions, p95/CI95,
  failure taxonomy and baseline comparison; see [docs/BENCHMARKING.md](docs/BENCHMARKING.md).
- FastAPI REST API, WebSocket telemetry, SQLite WAL persistence with Alembic migrations
  and an optional PostgreSQL backend; see [docs/DATABASE.md](docs/DATABASE.md).
- V3.1 CARLA 1.0 live-validation stack: version-aware server/connection lifecycle, a
  virtual ego vehicle (`role_name=hero`), RGB camera (`sensor.camera.rgb`) and LiDAR
  (`sensor.lidar.ray_cast`) ingestion, frame-ID synchronization, session-scoped control,
  an independent safety bridge, versioned scenarios, signed evidence and seven dashboard
  pages. Live execution is **BLOCKED on this host (LEVEL C)**; see
  [docs/V3_1_CARLA_LIVE.md](docs/V3_1_CARLA_LIVE.md).
- React 18 + TypeScript dashboard with twenty-one routes (nine V2, five V3 and seven
  V3.1) and English/Vietnamese UI.
- 221 automated backend tests (plus opt-in CARLA, SUMO and PostgreSQL integration tests),
  38 Vitest/RTL unit tests and 28 Playwright browser scenarios.
- CI workflows for backend tests, V3 simulation/evidence smoke tests, migrations, evidence
  integrity, frontend unit tests and browser E2E, Docker Compose config, and library
  validation.

CARLA and SUMO are **optional integrations**. The V3 adapters only detect availability;
V3.1 additionally implements the full CARLA pipeline but never starts a server on its own.
On the current host the V3 hardware gate reports **live CARLA as
`BLOCKED_BY_HARDWARE`** and SUMO as `NOT_INSTALLED`; the V3.1 gate reports
**`LEVEL_C_FIXTURE_DEV`** with live execution `BLOCKED`. See
[docs/v3/environment_report.json](docs/v3/environment_report.json) and
[docs/V3_1_CARLA_LIVE.md](docs/V3_1_CARLA_LIVE.md).

## V3: 3D simulation, sensors and fusion

V3 on branch `feature/v3-carla-integration` adds a sensor→perception→tracking→fusion lane,
a 3D dashboard, a `V3_EVIDENCE` package with tamper detection and a multi-seed
`V3_BENCHMARK`, without changing V2 routes or behaviour.

- **Live backend:** the local simulator, LiDAR-only. LiDAR points are synthesized from
  actor geometry and labelled `local_simulation`; the camera is `NOT_INSTALLED` and the
  dashboard shows an explicit "Camera feed unavailable" panel, never a fake image.
- **Not live:** CARLA 1.0 (`BLOCKED_BY_HARDWARE`), SUMO (`NOT_INSTALLED`), trained
  perception models (`DEMONSTRATION` / `NOT_INSTALLED`). Ground truth is used only for
  evaluation and labelled 3D boxes, never as detector input.
- **Pages:** `/simulator/3d`, `/simulator/lidar`, `/simulator/fusion`, `/simulator/camera`,
  `/system-health`.
- **API:** `/api/v3/*` and `/ws/v3/{simulation,sensors,telemetry}/{session_id}`.
- **Verification:** `python scripts/v3_smoke.py` runs a local session, verifies the
  evidence package and proves a tampered copy is rejected.

Full documentation: [docs/v3/README.md](docs/v3/README.md) — architecture, sensors, CARLA,
SUMO, benchmark, evidence, safety, dashboard and limitations.

## V3.1: CARLA live validation

V3.1 on branch `feature/v3.1-carla-live-validation` (stacked on PR #1) turns the V3
detection-only CARLA adapter into a complete, simulation-scoped live-validation pipeline.
It never fabricates sensor data: every live artifact carries `data_source: carla_live`,
and when CARLA is absent the stack reports `BLOCKED`, never `PASS`.

- **Hardware gate first.** `scripts/check_carla_environment.py` records CPU, RAM, GPU,
  CARLA package/server, Docker and RPC-port state into
  `reports/v3_1/environment-report.json` and decides `LEVEL_A_FULL_LIVE`,
  `LEVEL_B_LIMITED_LIVE` or `LEVEL_C_FIXTURE_DEV`.
- **Server and connection lifecycle.** `NOT_INSTALLED → … → RUNNING → STOPPED/ERROR`,
  client/server version matching, an actual client–server handshake, map load and
  `map_load_skipped` fallback for read-only servers. Unrelated processes are never
  terminated.
- **Virtual ego and sensors.** CARLA 1.0 blueprint discovery with `role_name=hero`,
  RGB camera 640×360 FOV 90 (BGRA→RGB), LiDAR `sensor.lidar.ray_cast` (4D float32 XYZI)
  exported as PLY/NPZ/JSON and labelled "CARLA SIMULATED LIDAR MEASUREMENT".
- **Frame-ID synchronization.** Bounded per-sensor buffers, missing/late/duplicate/
  out-of-order detection, no stale substitution, and a `synchronized_frame.json` record.
- **Control and safety.** Session/actor-validated control adapter with command expiry,
  profile limits, emergency stop, MODE A (CARLA Traffic Manager baseline) and MODE B
  (project AI), plus an independent safety bridge with collision, lane-invasion, missing
  sensor, timeout and emergency triggers.
- **Scenarios and evidence.** `SCN_01_BASIC_SPAWN` … `SCN_10_CLEANUP` (version 1.0) and a
  `V3_1_EVIDENCE` package with SHA-256 checksums under `reports/v3_1/runs/<run_id>/`.
- **API and dashboard.** `/api/v3_1/carla/*`,
  `/ws/v3_1/carla/{session,camera,lidar,telemetry}/{session_id}` and the routes
  `/simulator/carla`, `/simulator/carla/vehicles`, `/simulator/carla/camera`,
  `/simulator/carla/lidar`, `/simulator/carla/synchronization`,
  `/simulator/carla/telemetry` and `/simulator/carla/validation`.
- **Acceptance on this host.** LEVEL 1 (software integration) is complete and covered by
  fixture/API tests. LEVEL 2 (live CARLA) and LEVEL 3 (closed-loop) are **BLOCKED**: no
  compatible server, no NVIDIA GPU, and the gate denies live execution. No fixture result
  is counted as a live result.

Full documentation: [docs/V3_1_CARLA_LIVE.md](docs/V3_1_CARLA_LIVE.md) — setup on a
LEVEL A/B host, API, WebSocket protocol, scenarios, evidence layout and limitations.

### Overnight validation

[`.github/workflows/overnight-validation.yml`](.github/workflows/overnight-validation.yml)
runs the backend, frontend, Playwright, fixture vehicle/sensor and AI-contract checks
nightly at 16:00 UTC (23:00 Vietnam) and publishes `HUYTKING-OVERNIGHT-REPORT`, including
`FINAL_REPORT.md`, `summary.json` and a SHA-256 evidence manifest. CARLA live capture is a
separate opt-in workflow on an authorized `self-hosted, carla, gpu, linux, x64` runner; a
host without that runner reports `BLOCKED` instead of fabricating live data.

Details: [docs/OVERNIGHT_AUTOMATION.md](docs/OVERNIGHT_AUTOMATION.md).

## Quick start

### Prerequisites

| Tool | Version used |
| --- | --- |
| Python | 3.12 (3.11+ supported) |
| Node.js | 18+ (20+ recommended) |
| Git | any recent version |
| CARLA / SUMO / ROS 2 / GPU | **not required** |

### Windows (PowerShell)

```powershell
./scripts/setup.ps1
./scripts/dev.ps1
```

### Windows (Git Bash) or Linux/macOS

```bash
./scripts/setup.sh
./scripts/dev.sh
```

`setup` creates `backend/.venv`, installs backend dependencies and installs frontend
packages. `dev` starts the API on <http://127.0.0.1:8000> and the dashboard on
<http://127.0.0.1:5173>. Press `Ctrl+C` to stop both.

### Manual start

```bash
python -m venv backend/.venv
backend/.venv/Scripts/python -m pip install -r backend/requirements.txt   # Windows
# source backend/.venv/bin/activate && pip install -r backend/requirements.txt  # Linux/macOS

backend/.venv/Scripts/python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --reload
```

```bash
cd frontend
npm install
npm run dev
```

Useful URLs:

| URL | Purpose |
| --- | --- |
| <http://127.0.0.1:5173/dashboard> | Operations dashboard |
| <http://127.0.0.1:8000/docs> | OpenAPI / Swagger UI |
| <http://127.0.0.1:8000/api/health> | Health and readiness |
| `ws://127.0.0.1:8000/ws/telemetry` | Live telemetry stream |

After a frontend production build (`npm run build`), the backend also serves the SPA at
<http://127.0.0.1:8000/dashboard>.

### Docker (optional)

```bash
docker compose up --build                                              # SQLite, http://127.0.0.1:8000
POSTGRES_PASSWORD=change-me docker compose --profile postgres up --build  # http://127.0.0.1:8001
```

The image builds the dashboard in a Node stage and serves it from FastAPI on Python 3.12.
The PostgreSQL profile starts a database, runs migrations automatically and keeps evidence
in a separate volume. Docker is optional; local development does not require it.

## Architecture

```text
┌──────────────────────────── React dashboard (Vite, TS) ────────────────────────────┐
│ /dashboard  /simulator  /vehicles  /ai-lab  /scenarios  /analytics  /test-reports  │
│        REST (/api/*)                       WebSocket (/ws/telemetry)               │
└───────────────────────────────────┬────────────────────────────────────────────────┘
                                    │
┌───────────────────────────────────▼────────────────────────────────────────────────┐
│ FastAPI application (backend/app)                                                 │
│  api/        health · system · simulation · vehicles · scenarios · runs · models   │
│  services/   SimulationService · run_service · evidence · system_service           │
│  storage/    SQLite Database + repositories (WAL, idempotent schema, seeded)       │
└───────┬───────────────────────────────────────────────┬────────────────────────────┘
        │                                               │
┌───────▼─────────────────────────────┐   ┌─────────────▼──────────────────────────────┐
│ AI closed loop (backend/app)        │   │ Independent safety monitor                 │
│ perception → environment →          │   │ collision · imminent collision · lane      │
│ prediction → planning → control     │   │ boundary · road departure · spacing ·      │
│                                     │   │ signals · invalid state · sensor failure · │
│                                     │   │ missing telemetry · timeout · emergency    │
└───────┬─────────────────────────────┘   └─────────────┬──────────────────────────────┘
        │                                               │
┌───────▼───────────────────────────────────────────────▼────────────────────────────┐
│ Deterministic local simulator (simulation/local_simulator)                         │
│ maps · lanes · traffic lights · actors · kinematics · weather · collisions         │
└────────────────────────────────────────────────────────────────────────────────────┘
```

Every tick is deterministic for a given scenario, seed and overrides. The runtime hashes a
canonical telemetry series (tick, sim time, ego pose, actor poses, safety rules, collision
identifiers) with SHA-256, which the reproducibility endpoint recomputes and compares.

## Simulation module

- `simulation/local_simulator/geometry.py` — polylines, arc length, OBB/SAT collision.
- `simulation/local_simulator/maps.py` — lane graph, successors, traffic-light phases,
  route building, geometry exports.
- `simulation/local_simulator/world.py` — actors, scripted events, weather, sensor health.
- `simulation/local_simulator/engine.py` — world stepping, collision and lane checks.
- `simulation/local_simulator/dynamics.py` — kinematic bicycle model with friction,
  steering-rate limits and emergency deceleration.
- `simulation/local_simulator/profiles.py` — 10 virtual vehicle specifications and validation.
- `simulation/local_simulator/scenarios.py` — scenario loading, validation and summaries.
- `simulation/carla_adapter`, `simulation/sumo_adapter` — **detection only**, optional.

Maps: `straight_road`, `curved_road`, `highway`, `four_way`, `four_way_lights`, `merge`,
`roundabout`.

## AI pipeline

| Stage | Implementation | Honest claim |
| --- | --- | --- |
| Perception | Simulated sensor model reading ground-truth poses with range/visibility/failure gating | **No CV accuracy is claimed**; `ground_truth` is passthrough and `demo_perception` injects labelled synthetic noise |
| Tracking | Greedy nearest-neighbour association, age/confidence decay | Simulation-validated heuristic |
| Prediction | Constant-velocity extrapolation, 2 s horizon, uncertainty growth, route-corridor conflicts | Heuristic baseline, not a trained model |
| Planning | Deterministic lane-graph planner: obstacle follow/stop, signals, curvature and weather caps | Simulation-validated rules |
| Control | Longitudinal PID + lateral pure pursuit, profile-limited | Simulation-validated controller |
| Evaluation | Independent evaluator with metric definitions, checks and evidence files | Metrics are synthetic-simulation results only |

The optional `ai/` directory documents extension points and a model registry; it does not
ship trained weights or unlicensed datasets.

## Safety monitor

`backend/app/safety/monitor.py` is intentionally separate from the AI stack. It receives:

- raw ego pose and speed,
- actor poses and lane geometry,
- the simulator's own collision and lane-overrun results,
- signal phases and sensor health,
- the telemetry gap.

It emits, with per-rule cooldowns, the rules `collision`, `imminent_collision`,
`lane_boundary_violation`, `road_departure`, `unsafe_spacing`, `signal_crossed`,
`red_light_violation`, `yellow_light_crossing`, `invalid_simulation_state`,
`sensor_failure`, `missing_telemetry`, `simulation_timeout` and `emergency_stop`.
Critical rules latch and cause a simulation-only emergency stop. The monitor never trusts
planner or perception self-reported safety.

## Scenario library

Twenty scenarios ship in `simulation/scenarios/`:

| Difficulty | Scenarios |
| --- | --- |
| Easy | `scn_urban_straight`, `scn_curved_road`, `scn_highway` |
| Medium | `scn_four_way`, `scn_signalised_intersection`, `scn_roundabout`, `scn_lane_merge`, `scn_lead_braking`, `scn_rain`, `scn_reduced_visibility`, `scn_static_obstacle` |
| Hard | `scn_dense_traffic`, `scn_emergency_stop`, `scn_fog`, `scn_night`, `scn_pedestrian_crossing`, `scn_road_boundary`, `scn_sensor_dropout`, `scn_missing_sensor`, `scn_unexpected_obstacle` |

Each specification includes id, name, description, difficulty, environment, map, vehicle
profile, traffic and weather configuration, initial conditions, seed, time limit, expected
safety properties, evaluation configuration, sensor configuration, scripted events and tags.
Custom scenarios can be created through `POST /api/scenarios` and in the dashboard.

## Vehicle profiles

Ten **virtual** profiles: compact car, sedan, SUV, pickup truck, sports car, electric car,
bus, truck, delivery vehicle and autonomous research vehicle. Each includes dimensions,
mass, wheelbase, speed, steering, braking, acceleration, lateral dynamics and simulated
sensors. Profiles are not tied to any real make or model, and the dashboard labels them as
simulated.

## Evaluation and evidence

Every run produces an evidence package outside source control:

```text
reports/<run_id>/
├── evidence.json   # metadata, scenario, profile, model, config, seed, timeline,
│                   # metrics + definitions, checks, warnings, outcome, reproducibility
├── metrics.csv     # name, value, unit, formula, period, source, validity
└── events.csv      # merged simulation and safety timeline
```

Metric definitions live in `backend/app/evaluation/metrics.py` and include formula, unit,
period, data source and validity limits. Examples: `route_completion_pct`,
`collision_count`, `lane_violation_count`, `red_light_violation_count`,
`emergency_stop_events`, `unsafe_spacing_events`, `minimum_spacing_m`,
`average_speed_kmh`, `inference_latency_ms`, `sensor_availability_pct`,
`simulation_duration_s` and `reproducibility_verified`.

`POST /api/runs/{run_id}/verify-reproducibility` reruns the stored scenario configuration
and compares telemetry hashes. A mismatch is reported honestly, never hidden.

## REST and WebSocket API

All routes are under `/api` (the WebSocket is `/ws/telemetry`). Typed Pydantic schemas
validate requests and responses. Errors use a stable envelope:

```json
{ "error": { "code": "not_found", "message": "...", "details": {} } }
```

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/health` | Liveness, database, active session, safety boundary |
| GET | `/api/system/status` | Runtime, resources, counts and simulator inventory |
| GET | `/api/simulators` | Local, CARLA, SUMO, ROS 2 availability (detection only) |
| GET | `/api/maps` | Map library |
| GET | `/api/simulator/world` | Map geometry for the viewport |
| GET | `/api/simulator/status` | Active session plus latest frame |
| POST | `/api/simulator/start` | Start a live session (requires scenario + registered model) |
| POST | `/api/simulator/pause` | Pause the active session |
| POST | `/api/simulator/resume` | Resume the active session |
| POST | `/api/simulator/stop` | Stop and persist the run |
| POST | `/api/simulator/reset` | Stop and restart with the same configuration |
| GET/POST | `/api/vehicles` | List or create virtual profiles |
| GET/PUT/DELETE | `/api/vehicles/{profile_id}` | Read, update or delete a custom profile |
| GET/POST | `/api/scenarios` | List or create scenarios |
| GET | `/api/scenarios/{scenario_id}` | Full scenario specification |
| POST | `/api/scenarios/{scenario_id}/run` | Headless run with evidence |
| POST | `/api/scenarios/batch-run` | Batch runs with fixed seeds |
| GET | `/api/runs` | Run history |
| GET | `/api/runs/{run_id}` | Run detail |
| GET | `/api/runs/{run_id}/metrics` | Metrics, definitions and checks |
| GET | `/api/runs/{run_id}/events` | Simulation and safety event timeline |
| POST | `/api/runs/{run_id}/verify-reproducibility` | Same-seed hash comparison |
| GET | `/api/runs/{run_id}/export` | JSON evidence or CSV metrics/events |
| GET | `/api/reports` | Evidence package listing |
| GET | `/api/metrics/definitions` | Metric catalogue |
| GET | `/api/models` | AI model registry |
| GET/PUT | `/api/settings` | Application settings |

Live control calls require the `session_id` of the currently active simulation session;
unknown sessions are rejected with `404`. Frames broadcast over the WebSocket include ego
state, actors, signals, perception, prediction, planning, control, safety, environment,
weather and latency data.

## Dashboard

Routes: `/dashboard`, `/simulator`, `/vehicles`, `/ai-lab`, `/scenarios`, `/analytics`,
`/benchmarks`, `/test-reports`, `/settings`, the V3 routes
`/simulator/3d`, `/simulator/lidar`, `/simulator/fusion`, `/simulator/camera` and
`/system-health`, and the V3.1 routes `/simulator/carla`,
`/simulator/carla/vehicles`, `/simulator/carla/camera`, `/simulator/carla/lidar`,
`/simulator/carla/synchronization`, `/simulator/carla/telemetry` and
`/simulator/carla/validation`.

- Dark professional lab theme with cyan/blue accents, responsive down to mobile.
- All data comes from the API; there are no mock metrics in the UI.
- English and Vietnamese labels (persisted in `localStorage`).
- Canvas viewport renders map geometry, actors, signals, route, perception tracks,
  prediction conflicts and the ego vehicle.
- Scenario editor, batch runner, vehicle editor, evidence downloads and reproducibility
  verification are available in the browser.
- The V3.1 pages label every value as `CARLA live`, `fixture` or `ground truth`; when the
  hardware gate blocks live execution they show the recorded gate reason and an explicit
  empty state instead of placeholder sensor images.

## Testing

```bash
# Backend (unit, safety, API, determinism, migrations, adapters, workflows)
backend/.venv/Scripts/python -m pytest backend/tests -q

# Frontend unit tests (Vitest + React Testing Library)
cd frontend && npm test

# Frontend browser E2E (Playwright; installs Chromium once)
cd frontend && npm run test:e2e:install && npm run test:e2e

# Frontend lint, typecheck + production build
cd frontend && npm run lint && npm run build

# Evidence validator: generates a run in a temp dir and verifies the package
backend/.venv/Scripts/python scripts/verify_evidence.py --self-test

# V3 smoke: local LiDAR session -> evidence package -> tamper rejection
backend/.venv/Scripts/python scripts/v3_smoke.py

# V3.1 CARLA smoke: software checks always; live checks only on a gated live host
backend/.venv/Scripts/python scripts/v3_1_carla_smoke.py

# V3.1 live tests (skipped with "BLOCKED" unless UAA_CARLA_LIVE=1 and RPC is open)
backend/.venv/Scripts/python -m pytest backend/tests/test_carla_live.py -q -m carla_live
```

Test modules cover geometry, dynamics, tracking, prediction, library validation, every
safety rule (including fabricated fault snapshots), deterministic telemetry hashes, the
HTTP contract, evidence generation/verification, JSON/CSV exports, reproducibility,
migrations (fresh, legacy V1/V2, downgrade, FK cascades, concurrency), optional adapter
honesty, live session control, V3 sensor decoding/synchronization, LiDAR-only perception,
fusion fixtures, safety rules, V3 evidence tamper detection and the V3 benchmark. V3.1
adds fixture coverage for the version gate, connection lifecycle, ego spawning, RGB/LiDAR
decoding, frame synchronization, control expiry, the safety bridge, evidence tampering,
all ten scenarios, the API contract and the dashboard. The browser suite exercises all
twenty-one routes plus scenarios, simulator, benchmarks, V3 live session rendering and
evidence verification. CI runs the same commands without CARLA, SUMO, ROS 2 or a GPU;
live adapter tests are skipped unless explicitly enabled and are never counted as passes.
Details: [docs/TESTING.md](docs/TESTING.md), [docs/v3/README.md](docs/v3/README.md) and
[docs/V3_1_CARLA_LIVE.md](docs/V3_1_CARLA_LIVE.md).

## Configuration

The application configuration uses `UAA_*` variables; the V3.1 CARLA integration adds
`CARLA_*` variables documented in `simulation/carla/config.example.yaml`. See
[`.env.example`](.env.example).

| Variable | Default | Meaning |
| --- | --- | --- |
| `UAA_ENV` | `development` | Environment label |
| `UAA_HOST` / `UAA_PORT` | `127.0.0.1` / `8000` | Bind address |
| `UAA_DB_PATH` | `backend/data/autopilot.db` | SQLite file |
| `UAA_DATABASE_URL` | unset | Select PostgreSQL with `postgresql://…`; see [docs/DATABASE.md](docs/DATABASE.md) |
| `UAA_REPORTS_DIR` | `reports` | Evidence output directory |
| `UAA_LOG_LEVEL` | `INFO` | Structured log level |
| `UAA_DEFAULT_SIMULATOR` | `local` | Default simulator id |
| `UAA_DEFAULT_LANGUAGE` | `en` | Dashboard default language |
| `UAA_WS_MAX_QUEUE` | `120` | WebSocket backlog per client |
| `UAA_ENABLE_CARLA_PROBE` | `true` | Allow optional CARLA detection probe |
| `UAA_CORS_ORIGINS` | localhost:3000/5173 | Allowed browser origins |
| `UAA_CARLA_LIVE` | unset | Explicit opt-in for live V3.1 CARLA operations; ignored when the hardware gate is closed |
| `CARLA_HOST` / `CARLA_RPC_PORT` | `127.0.0.1` / `2000` | CARLA 1.0 RPC endpoint; private hosts only |
| `CARLA_PROFILE` | `LOW` | `LOW` / `STANDARD` / `HIGH` resource profile |
| `CARLA_APPROVED_HOSTS` | empty | Private hosts allowed beyond localhost |

Frontend: `VITE_API_BASE` overrides the API base URL; when unset, Vite proxies `/api` and
`/ws` to `127.0.0.1:8000`.

Schema changes are managed by Alembic and applied automatically at start-up; existing
V1 databases are upgraded in place after a backup. See [docs/DATABASE.md](docs/DATABASE.md)
and [docs/MIGRATION_V2.md](docs/MIGRATION_V2.md).

## Repository layout

```text
universal-autopilot-ai/
├── backend/
│   ├── app/
│   │   ├── api/            REST + WebSocket routers
│   │   ├── control/        PID + pure pursuit
│   │   ├── core/           config, errors, ids, logging, ws fan-out
│   │   ├── evaluation/     evaluator + metric definitions
│   │   ├── models/         AI model registry loader
│   │   ├── perception/     sensor model, environment snapshot, tracker, CV interface
│   │   ├── planning/       rule-based lane planner
│   │   ├── prediction/     constant-velocity predictor
│   │   ├── safety/         independent safety monitor
│   │   ├── schemas/        Pydantic request/response models
│   │   ├── services/       simulation, runs, benchmarks, evidence, system status
│   │   ├── simulator/      closed-loop runtime
│   │   ├── storage/        SQLite/PostgreSQL layers, repositories, Alembic helpers
│   │   └── v3_1/           CARLA V3.1 REST router, WebSocket channels and schemas
│   ├── migrations/         Alembic environment and revisions
│   ├── tests/              pytest suite
│   └── requirements*.txt
├── frontend/               React + TypeScript + Vite dashboard
│   ├── e2e/                Playwright browser scenarios
│   ├── src/**/*.test.*     Vitest + React Testing Library unit tests
│   └── playwright.config.ts
├── simulation/             local simulator, maps, scenarios, profiles, adapters
│   ├── carla/              V3.1 CARLA 1.0 config, lifecycle, sensors, sync, control,
│   │                       safety bridge, evidence and scenarios
│   └── carla_env/          isolated CARLA client environment guide (no wheel committed)
├── ai/                     extension points and model registry (no weights)
├── datasets/               synthetic-only metadata policy
├── reports/                generated evidence (git-ignored; V3.1 final report excepted)
├── scripts/                setup/dev/test helpers, library + evidence validators, profiler,
│                           CARLA environment gate and V3.1 smoke check
├── docs/                   architecture, simulation, AI, API, testing, safety, database,
│                           benchmarking, CARLA/SUMO, V3, V3.1 audit and live-validation
│                           guides, V2 audit and migration guides
├── Dockerfile              multi-stage image (dashboard build + FastAPI runtime)
├── docker-compose.yml      SQLite stack and optional PostgreSQL profile
├── .github/workflows/      CI, code-quality and optional external-simulator jobs
├── .env.example
└── LICENSE
```

## Safety statement

Universal Autopilot AI is a **simulation-only** research platform.

- It does not connect to or control real vehicle actuators.
- It does not send steering, throttle, braking or gear commands to real vehicles.
- It does not write to CAN, OBD-II, vehicle ECUs or automotive control networks.
- It does not connect ROS 2 control topics to real vehicle hardware.
- It provides no automatic real-road deployment functionality.
- It does not present simulator performance as proof of real-world safety.
- It does not claim compatibility with every (or any) real vehicle.

See [docs/SAFETY.md](docs/SAFETY.md) for the full boundary and monitoring design.