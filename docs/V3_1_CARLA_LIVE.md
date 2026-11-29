# V3.1 — CARLA Live Validation

Simulation-only integration for CARLA 1.0 (Unreal Engine 5) with a synchronous RGB
camera + LiDAR pipeline, frame-ID synchronization, scoped virtual-vehicle control,
an independent safety bridge, signed evidence and a dedicated dashboard.

> Nothing here connects to real vehicles, steering or brake actuators, CAN/OBD-II
> or ECUs. CARLA results are simulation evidence and never certify real-world
> safety. Live execution requires an explicit hardware gate plus `UAA_CARLA_LIVE=1`.

## Current status on this host

`scripts/check_carla_environment.py` reports **LEVEL_C_FIXTURE_DEV** and
`hardware_gate.allowed = false`:

- i7-5600U (2C/4T), 7.9 GB RAM, Intel HD 5500 (~1 GB shared), no CUDA/NVIDIA,
  no Docker, no CARLA package/server, RPC ports 2000–2002 closed.
- The full software stack is implemented and exercised by fixture tests.
- Live endpoints answer HTTP 409 `carla_live_unavailable` with the recorded reason.
- `@pytest.mark.carla_live` tests are **skipped** with `BLOCKED: no live CARLA
  server`. They are never replaced by fixture results.
- Acceptance: **LEVEL 1 (software integration) complete; LEVELS 2–3 BLOCKED**.

Regenerate the gate report:

```bash
backend/.venv/Scripts/python scripts/check_carla_environment.py
```

Machine-readable output: `reports/v3_1/environment-report.json` (git-ignored).

## Running on a compatible host (LEVEL A / LEVEL B)

Prerequisites:

1. CARLA **1.0** server (UE5) reachable on `127.0.0.1:2000` (or an explicitly
   approved private host via `CARLA_APPROVED_HOSTS`). Never expose RPC ports publicly.
2. The matching CARLA Python wheel in the **dedicated** environment, never in the
   backend venv. See `simulation/carla_env/README.md` and
   `simulation/carla/requirements.txt`.
3. An environment report recorded by `scripts/check_carla_environment.py` with
   `hardware_gate.allowed = true`.

```bash
# 1. Record the gate report on the target host
backend/.venv/Scripts/python scripts/check_carla_environment.py

# 2. Explicitly opt in for this process only
export UAA_CARLA_LIVE=1           # PowerShell: $env:UAA_CARLA_LIVE="1"

# 3. Start the backend; the dashboard reads /api/v3_1/carla/*
backend/.venv/Scripts/python -m uvicorn backend.app.main:app --port 8000

# 4. Smoke check (software checks always run; live run only when gate+flag+port pass)
backend/.venv/Scripts/python scripts/v3_1_carla_smoke.py

# 5. Live tests (only on a live host)
backend/.venv/Scripts/python -m pytest backend/tests/test_carla_live.py -q -m carla_live
```

Configuration defaults (`simulation/carla/config.example.yaml`): host `127.0.0.1`,
RPC `2000`, expected version `1.0`, fixed delta `0.05`, map `Town01`, profile `LOW`.
Profiles: `LOW` 640×360 / 16-ch LiDAR / 60k pts/s; `STANDARD` 1280×720 / 32-ch /
120k; `HIGH` 1920×1080 / 64-ch / 300k.

## Architecture

```
simulation/carla/
  config.py          typed config, LOW/STANDARD/HIGH presets, flat-YAML parser
  lifecycle.py       server states NOT_INSTALLED…ERROR, hardware gate, owned-process stop
  connection.py      handshake-verified client, world manager, health monitor
  session.py         isolated synchronous session, spawn/destroy, frame collection
  vehicle.py         profile→blueprint→actor mapping (role_name="hero")
  sensors.py         RGB camera + LiDAR wrappers (never synthesise measurements)
  decode.py          BGRA→RGB, PNG, PLY/NPZ/JSON writers (stdlib-only)
  processing.py      RGB/LiDAR processing, UE→camera coordinate projection
  sync.py            frame-ID synchronization with bounded buffers
  control.py         MODE A Traffic Manager / MODE B project AI, TTL, e-stop latch
  safety_bridge.py   independent safety monitor (9 trigger classes)
  evidence.py        V3_1_EVIDENCE writer + verifier (recursive SHA-256)
  scenarios.py       SCN_01…SCN_10 (version 1.0)
  perception.py      honest CameraFrameProvider + separate ground-truth evaluator
  service.py         orchestration behind the API
```

Session lifecycle: `IDLE → RUNNING ⇄ PAUSED → STOPPED` (`ERROR` on failure).
Only the orchestrator ticks the world; `stale_substitution` is always `false`.

## API surface

Base prefix `/api/v3_1/carla`. Live mutations answer 409 with
`error.details.code = "carla_live_unavailable"` when the gate/flag blocks them.

| Method | Path | Purpose |
|---|---|---|
| GET | `/status` | gate, server, connection, sessions, scenarios, perception |
| GET | `/version` | expected/client/server versions and compatibility |
| GET | `/maps`, `/vehicles` | server-advertised maps and blueprints + ego actors |
| POST | `/connect`, `/disconnect` | verified handshake / teardown |
| POST | `/session/start` | isolated synchronous session (spawn optional) |
| GET | `/session/{id}` | full session snapshot incl. telemetry/events tails |
| POST | `/session/{id}/pause`, `/resume`, `/stop` | lifecycle control |
| POST | `/vehicle/spawn`, `/vehicle/destroy` | virtual ego management |
| GET | `/sensors?session_id=`, `/sensors/{id}?session_id=` | sensor inventory/details |
| GET | `/camera/latest`, `/lidar/latest` | latest decoded live measurement metadata |
| GET | `/synchronization/status` | sync snapshot + latest observation |
| GET | `/scenarios`, `/scenarios/{id}` | versioned specs |
| POST | `/validation/run` | bounded live run → signed evidence |
| GET | `/validation/{run_id}`, `/evidence/{run_id}`, `/runs` | reports and packages |

WebSocket (read-only fan-out of real session state):
`/ws/v3_1/carla/{session|camera|lidar|telemetry}/{session_id}`.
Messages: bootstrap `{"type": "v3_1_<channel>", "data": ...}`, `"next"`/`"tick"`
advances a RUNNING session in a worker thread, `"status"`/`"ping"` republish.

## Dashboard routes

`/simulator/carla` (overview + gate), `/simulator/carla/vehicles`,
`/simulator/carla/camera`, `/simulator/carla/lidar`,
`/simulator/carla/synchronization`, `/simulator/carla/telemetry`,
`/simulator/carla/validation`.

Every view is bound to the real backend: a blocked host shows the gate reason and
empty states, never mock frames. Data-source badges distinguish **CARLA live**,
**Fixture** and **Ground truth**; the camera page never renders a placeholder image
and the LiDAR page always carries the label `CARLA SIMULATED LIDAR MEASUREMENT`.

## Scenarios (v1.0)

| ID | Title |
|---|---|
| SCN_01_BASIC_SPAWN | Synchronous session with one virtual ego vehicle |
| SCN_02_MAP_DISCOVERY | Map discovery and controlled map selection |
| SCN_03_EGO_VEHICLE | Ego vehicle profile mapping and telemetry |
| SCN_04_RGB_CAMERA | Real RGB frames from `sensor.camera.rgb` |
| SCN_05_LIDAR | Real LiDAR sweeps from `sensor.lidar.ray_cast` |
| SCN_06_SYNCHRONIZED_FRAMES | Camera and LiDAR matched by frame ID |
| SCN_07_VEHICLE_TELEMETRY | Frame-aligned ego telemetry stream |
| SCN_08_CONTROL_SAFETY | Scoped control and independent safety stop |
| SCN_09_EVIDENCE_EXPORT | Evidence package with SHA-256 manifest |
| SCN_10_CLEANUP | Deterministic actor and sensor cleanup |

## Control and safety

- **MODE A** `TRAFFIC_MANAGER`: CARLA's Traffic Manager drives; labelled as a
  baseline, never as project autonomy. Project-AI commands are rejected.
- **MODE B** `PROJECT_AI`: project commands only; every command expires (`ttl_s`),
  must satisfy range checks, throttle/brake exclusivity and speed limits, and only
  reaches an actor inside a RUNNING session.
- Emergency stop latches until explicitly reset and applies `brake=1.0` to the
  simulation actor only.
- Safety triggers: `EMERGENCY_STOP`, `SESSION_NOT_RUNNING`, `SESSION_PAUSED`,
  `COLLISION`, `LANE_INVASION`, `CAMERA_FRAME_MISSING`, `LIDAR_FRAME_MISSING`,
  `EMERGENCY_LATCHED`, `COMMAND_TIMEOUT`, `INVALID_OR_STALE_COMMAND`, `OVERSPEED`.
  Severe triggers → `STOP`; others → `PAUSE`.

## Evidence

`reports/v3_1/runs/<run_id>/` (git-ignored) contains:

```
run.json  world.json  vehicle.json  sensor_config.json
telemetry.jsonl  events.jsonl  metrics.json  validation_report.json
synchronized_frames/frame_XXXXXX.json
camera/camera_XXXXXX.png        (only for real frames)
lidar/lidar_XXXXXX.{ply,npz,json}  (only for real sweeps)
checksums.json  manifest.json   (recursive SHA-256, total_bytes, manifest_sha256)
```

Verify any package:

```bash
backend/.venv/Scripts/python scripts/verify_evidence.py reports/v3_1
```

The verifier dispatches on schema `V3_1_EVIDENCE`. Large datasets are never
committed; the run directories are git-ignored.

## Tests

| Suite | What it proves |
|---|---|
| `backend/tests/test_carla_v3_1.py` (24) | config, lifecycle states, decode/processing math, frame-ID sync, vehicle, control, safety (9 cases), evidence, scenarios, perception honesty, fake-CARLA session/service flows |
| `backend/tests/test_v3_1_api.py` (7) | honest 409 blocked status, 404/422, scenario endpoints, fixture-backed HTTP+WS end-to-end flow |
| `backend/tests/test_carla_live.py` | live handshake + 5-frame synchronized evidence; `carla_live` marker |
| `frontend/src/pages/SimulatorCarla.test.tsx` (5) | blocked gate, no placeholder camera image, LiDAR label, stale substitution disabled, no fabricated runs |

Live tests require `UAA_CARLA_LIVE=1` and a reachable compatible server; otherwise
they are SKIPPED and reported BLOCKED. Fixture tests are never counted as live tests.