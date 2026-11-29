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
6. **Fixtures are not live runs.** V3.1 fixture tests exercise the real control flow against
   a fake `carla` module and are reported as fixture coverage. Live CARLA tests carry the
   `carla_live` marker and are skipped with `BLOCKED` when no server is reachable; a
   skipped or blocked test is never counted as a pass.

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
| `test_simulation_config.py` | Validated timestep, override bounds, perception `dt` propagation |
| `test_ai_interfaces.py` | Typed protocol conformance of perception, prediction, planning, control and safety |
| `test_benchmarks.py` | Multi-seed aggregation, distributions, failure taxonomy, baseline comparison |
| `test_evidence_integrity.py` | Manifest checksums, tamper detection, schema validation, missing files |
| `test_migrations.py` | Fresh head, downgrade/upgrade round trip, legacy V1/V2 stamping, orphan cleanup, FK rejection and cascades, concurrent writes, backend selection |
| `test_adapters.py` | CARLA/SUMO detection honesty with fixtures; live tests skipped unless opt-in |
| `test_postgres_integration.py` | Opt-in PostgreSQL integration; skipped when `UAA_TEST_POSTGRES_URL` is unset |
| `test_carla_v3_adapter.py` | CARLA 1.0 fixture adapter: version gate, sync settings, spawning, sensor queues, cleanup, no real-vehicle path |
| `test_sumo_v3_adapter.py` | SUMO adapter offline fixture and honest-unavailable paths |
| `test_v3_sensors.py` | CARLA buffer decoders, filters, downsampling, dataset budget, synchronizer states |
| `test_v3_pipeline.py` | Synthetic LiDAR, clustering, tracking, evaluation, LiDAR dropout/recovery |
| `test_v3_perception.py` | Clusterer/tracker units and fusion fixtures (`fused`, `camera_only`, `lidar_only`) |
| `test_v3_safety.py` | Every V3 safety rule, warning vs critical latch, emergency-stop latency |
| `test_v3_evidence.py` | `V3_EVIDENCE` happy path, tamper/missing-file/schema rejection |
| `test_v3_api.py` | `/api/v3` status, models, scenarios/groups, session lifecycle, frames, fusion, safety, evidence, benchmarks |
| `test_carla_v3_1.py` | V3.1 fixture suite: profiles, version gate, connection lifecycle, ego spawn, RGB BGRA→RGB decode, LiDAR XYZI + PLY/NPZ export, frame-ID synchronization (missing/late/duplicate/out-of-order), coordinate transforms, control expiry/limits/emergency stop, safety bridge, ten scenarios, evidence checksums and tamper rejection, service end-to-end |
| `test_v3_1_api.py` | `/api/v3_1/carla` status, gate-blocked 409 responses, session lifecycle, sensor/sync endpoints, scenarios, validation, evidence, runs |
| `test_carla_live.py` | Opt-in live CARLA 1.0 handshake and synchronized camera+LiDAR evidence; `carla_live` marker, skipped with `BLOCKED` without a reachable server |

## Frontend checks

```bash
cd frontend
npm run lint       # ESLint, zero warnings
npm test           # Vitest + React Testing Library (jsdom)
npm run build      # tsc --noEmit + Vite production build
```

`tsconfig` enables strict mode and unused-symbol checks, so the build is also a typecheck.

| Unit suite | Coverage |
| --- | --- |
| `src/lib/format.test.ts` | Number, percent, time and duration formatting |
| `src/lib/api.test.ts` | Error envelopes, abort timeouts with fake timers, request options |
| `src/i18n.test.tsx` | EN/VI switching, persistence, interpolation |
| `src/components/ErrorBoundary.test.tsx` | Fallback rendering and recovery |
| `src/components/ui.test.tsx` | Status badges, empty states, stats |
| `src/pages/Scenarios.test.tsx` | Card rendering, search filter, difficulty filter |
| `src/pages/SimulatorCamera.test.tsx` | Camera page shows "Camera feed unavailable", `NOT_INSTALLED`, honesty constraints and no `<img>` |
| `src/pages/SimulatorCarla.test.tsx` | V3.1 gate banner and blocked reason, no placeholder camera image, LiDAR label/point count, synchronization status, blocked validation and empty runs |

### Browser E2E (Playwright)

Playwright starts an isolated stack on ports `5174` (dashboard) and `8101` (API) with a
temporary SQLite database under `frontend/.e2e/`, so a developer instance on 8000/5173 is
never touched. The local default browser channel is Microsoft Edge (`msedge`); CI sets
`PLAYWRIGHT_CHANNEL=chromium` after installing Chromium.

```bash
cd frontend
npm run test:e2e:install
npm run test:e2e
```

| Spec | Coverage |
| --- | --- |
| `e2e/routes.spec.ts` | Every route renders its heading without page errors; sidebar navigation reaches each page |
| `e2e/scenarios.spec.ts` | Run a scenario from the library, follow the evidence link; benchmark selection guard |
| `e2e/simulator.spec.ts` | Live session start, WebSocket connected state, RUNNING → STOPPED status |
| `e2e/reports.spec.ts` | Headless run appears in reports; "Verify integrity" returns Evidence valid; missing-run URL stays usable |
| `e2e/v3-session.spec.ts` | Starts a local V3 session, renders the 3D scene and LiDAR canvas, checks `local_simulation` / `lidar_only` frame and no page errors |

Failure screenshots, traces and the isolated database are written under
`frontend/.e2e/` (git-ignored) and uploaded as CI artifacts on failure.

## Evidence validator

`scripts/verify_evidence.py` recomputes manifest and per-file SHA-256 checksums and
validates the evidence JSON schema:

```bash
backend/.venv/Scripts/python scripts/verify_evidence.py reports       # existing packages
backend/.venv/Scripts/python scripts/verify_evidence.py --self-test   # temp run, end to end
```

Exit code `0` means every package is valid; `1` means at least one failed; `2` means no
packages were found. The CI evidence job runs both the unit tests and `--self-test`.

## V3 smoke test

`scripts/v3_smoke.py` drives the V3 API end to end in a temporary environment: local
LiDAR-only session, frame/source checks, evidence package written and verified, then a
tampered copy must be rejected. It contacts no CARLA or SUMO server.

```bash
backend/.venv/Scripts/python scripts/v3_smoke.py
```

Exit code `0` means all checks passed (currently 11/11); the JSON summary lists each
check by name.

## V3.1 CARLA smoke test

`scripts/v3_1_carla_smoke.py` always runs the software checks (config profiles, frame-ID
synchronization, WebSocket channel list, ten versioned scenarios, API prefix/version) and
reports the hardware gate. A live validation run happens only when the gate allows it,
`UAA_CARLA_LIVE=1` is set **and** the RPC port is open; otherwise the summary says
`"live_execution": "BLOCKED"` with a reason. A fixture result is never substituted.

```bash
backend/.venv/Scripts/python scripts/v3_1_carla_smoke.py
backend/.venv/Scripts/python -m pytest backend/tests/test_carla_live.py -q -m carla_live
```

On this LEVEL C host the smoke exits `0` for the software checks and the live run is
`BLOCKED`; the live pytest module is skipped with the same reason.

## CI

`.github/workflows/ci.yml`:

- **backend**: Python 3.12, runtime + dev requirements, full pytest suite;
- **v3**: V3 sensor/perception/API/evidence tests plus `scripts/v3_smoke.py`
  (local session → verified evidence → tamper rejection);
- **migrations**: migration tests plus a fresh Alembic CLI upgrade to head `0003`;
- **evidence**: evidence-integrity tests plus a generated package verification;
- **frontend**: Node 20, `npm ci`, lint, Vitest unit tests, typecheck + build;
- **e2e**: Python + Node + Chromium, isolated stack, Playwright suite, failure artifacts;
- **library**: validate every map, profile and scenario JSON;
- **docker**: `docker compose config -q` (image build is a local/release step).

`.github/workflows/code-quality.yml`:

- Ruff lint and formatting check for `backend`, `simulation`, `scripts`;
- TypeScript typecheck and ESLint;
- no CARLA dependency and no deployment step.

`.github/workflows/external-sims.yml` (manual or weekly):

- CARLA/SUMO live adapter tests on self-hosted runners labelled `carla`/`sumo`;
- gated by repository variables `CARLA_RUNNER_ENABLED` / `SUMO_RUNNER_ENABLED`;
- skipped by default, which is the honest result when no simulator is installed.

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

- Live CARLA/SUMO/ROS 2 runtime behaviour (not installed; adapters detect only and the
  live tests are skipped unless a simulator is provided). See
  [CARLA_INTEGRATION.md](CARLA_INTEGRATION.md) and [SUMO_INTEGRATION.md](SUMO_INTEGRATION.md).
- V3.1 live CARLA acceptance: on this host the hardware gate is `LEVEL_C_FIXTURE_DEV` and
  `allowed = false` (no compatible server, no NVIDIA GPU, RPC ports closed). LEVEL 2 and
  LEVEL 3 remain **BLOCKED**; the fixture suite proves the software paths only. See
  [V3_1_CARLA_LIVE.md](V3_1_CARLA_LIVE.md).
- PostgreSQL is exercised only by the opt-in integration test; CI does not start a server.
- The Docker image is authored but not built in this environment (Docker unavailable).
  CI validates the Compose file only.
- Real-vehicle interfaces (intentionally absent).
- Long-duration soak tests and multi-process deployment.
- Browser rendering on Safari/Firefox (Chromium/Edge only).