# Testing Strategy

## Principles

1. **Determinism first.** Every simulation test is seed-controlled; no test depends on wall
   clock time or network access.
2. **Safety is tested adversarially.** The monitor is exercised with fabricated raw snapshots,
   independent of the planner, so a planner bug cannot hide a monitor bug.
3. **Evidence is verified, not assumed.** Workflow tests assert that evidence files exist and
   that exports match the stored run.
4. **Isolation.** Tests use a temporary `UAA_DB_PATH` and `UAA_REPORTS_DIR`, so developer data
   is never touched.
5. **Optional dependencies stay optional.** CI runs without CARLA, SUMO, ROS 2 or a GPU; the
   CARLA probe is disabled.

## Backend suite

Run:

```bash
backend/.venv/Scripts/python -m pytest backend/tests -q
```

| Module | Coverage |
| --- | --- |
| `test_geometry.py` | Projection, arc length, interpolation, offsets, OBB/SAT, point-in-polygon |
| `test_dynamics.py` | Acceleration limit, emergency braking, steering rate, friction, zero speed |
| `test_tracking.py` | Track creation, association, confidence decay, deletion, reset |
| `test_prediction.py` | Horizon, ego future, uncertainty growth, conflict vs offscreen tracks |
| `test_library.py` | 10 profiles, 7 maps with valid lane graphs, 20 valid unique scenarios, invalid specs |
| `test_safety_monitor.py` | Clean tick, collision, imminent collision, lane/road departure, invalid state, sensor failure, missing telemetry, spacing, timeout, red light |
| `test_runtime_determinism.py` | Identical telemetry hash and outcome for repeated seeds; safety boundary metadata |
| `test_api.py` | Health, system, maps, vehicle CRUD, scenarios, error envelopes, models, metrics, settings, analytics |
| `test_workflow.py` | Headless run, evidence files, JSON/CSV exports, reproducibility, reports, batch, live session controls and isolation |

## Frontend checks

```bash
cd frontend
npm run lint       # ESLint, zero warnings
npm run build      # tsc --noEmit + Vite production build
```

`tsconfig` enables strict mode and unused-symbol checks, so the build is also a typecheck.

## CI

`.github/workflows/ci.yml`:

- backend job: Python 3.12, install runtime + dev requirements, run pytest;
- frontend job: Node 20, `npm ci`, lint, build;
- library job: validate every map, profile and scenario JSON.

`.github/workflows/code-quality.yml`:

- Ruff lint and formatting check for `backend`, `simulation`, `scripts`;
- TypeScript typecheck and ESLint;
- no CARLA dependency and no deployment step.

## Manual end-to-end validation

The release checklist is:

1. start the backend and dashboard;
2. confirm `/api/health` and the dashboard load;
3. start a live session, confirm WebSocket telemetry and recorded events;
4. trigger a fault scenario and confirm safety events and an emergency stop;
5. stop and reset the session;
6. run every scenario headlessly and inspect evidence packages;
7. verify reproducibility on a completed run;
8. download JSON and CSV exports and confirm consistency;
9. run the backend suite and the frontend build;
10. confirm git history and remote state.

Results are reported with actual command output; nothing is marked as passed without evidence.

## What is not tested

- CARLA/SUMO/ROS 2 runtime behaviour (not installed; adapters detect only).
- Browser rendering beyond build/lint and manual checks.
- Real-vehicle interfaces (intentionally absent).
- Long-duration soak tests and multi-process deployment.