# V2 Upgrade Audit — Universal Autopilot AI

> Scope: audit of the existing V1 source tree before V2 changes. Nothing was
> recreated or deleted. Each finding is classified by severity and tied to the
> file that contains the behaviour. Findings marked **P0/P1** are fixed in V2;
> lower-severity items are tracked for follow-up.

## Severity definitions

| Level | Meaning |
| --- | --- |
| **P0** | Correctness/safety-evidence defect that can silently produce wrong or unverifiable results. Fix before anything else. |
| **P1** | Missing capability required for trustworthy benchmarking, reproducibility or integration. Fix in V2. |
| **P2** | Hardening / developer-experience / scalability gap. Fix where feasible in V2. |
| **P3** | Nice-to-have or cosmetic. Track only. |

## Baseline (measured before V2 changes)

- Branch `main`, clean tree, latest V1 commit `ce63699`.
- `pytest backend/tests` → **54 passed**.
- `ruff check` → clean; `ruff format --check` → clean.
- Frontend `tsc --noEmit` + `vite build` → OK; `eslint` → OK.
- API `GET /api/health` → 200; web dev/preview → 200.
- Live validation harness: 41/41 checks, 20/20 scenarios pass, 0 collisions,
  reproducibility hash matches.

## Findings

### P0 — must fix first

| # | Finding | Evidence | Impact | V2 action |
| --- | --- | --- | --- | --- |
| P0-1 | Simulation timestep is a module constant and `step(dt)` accepts any value without validation. | `simulation/local_simulator/engine.py:13` (`DEFAULT_DT`), `:48-49` (`dt = dt or self.dt`) | Non-finite/negative/huge `dt` can corrupt integration and silently change physics. Results are not tied to a declared, validated timestep. | Add a validated `TimestepConfig` (rejects `<=0`, non-finite, `> 0.5 s`, warns on very small), accept `dt` from settings/scenario/override, and record the effective `dt` in the run config. |
| P0-2 | Perception tracker is stepped with a hardcoded `dt=0.1` regardless of the simulator timestep. | `backend/app/perception/engine.py:87` | If the engine timestep changes, track velocities/uncertainty are wrong; perception is decoupled from the declared physics rate. | Thread the runtime `dt` into `PerceptionEngine.process(..., dt)`. |
| P0-3 | Evidence packages are not tamper-evident and are not schema-validated. | `backend/app/services/evidence.py:93-164` (no manifest/checksums, `evidence_version: "1.0"`) | A stakeholder cannot prove `evidence.json`/CSVs were not modified; no machine check that the package is complete. | Emit `manifest.json` with per-file SHA-256 + sizes, embed a manifest checksum, add `verify_evidence` service + API, add JSON-schema validation. |

### P1 — required for trustworthy V2

| # | Finding | Evidence | Impact | V2 action |
| --- | --- | --- | --- | --- |
| P1-1 | No statistical benchmarking. `batch_run` accepts up to 10 repeats and returns raw rows only. | `backend/app/services/run_service.py:196-243` | Cannot answer "is scenario X robust across seeds?" No mean/median/std/CI or failure taxonomy. | New `benchmark_service` with multi-seed runs, distribution stats, confidence intervals, failure categories, baseline comparison; API + dashboard. |
| P1-2 | No separation of demonstration vs validated models at the run level. | `backend/app/models/registry.py` status field only; `runtime.py:326` records `perception_mode` only | Users can mistake a demo stack for a validated one. | Expose model `status`/`validated` in run summary and UI; block "validated" claims for demo modes. |
| P1-3 | AI interfaces are concrete classes rather than typed protocols. | `perception/engine.py`, `prediction/engine.py`, `planning/planner.py`, `control/controller.py`, `safety/monitor.py` | Hard to swap implementations or assert interface contracts. | Add `backend/app/ai/interfaces.py` protocols and adapters; add contract tests. |
| P1-4 | CARLA/SUMO adapters are detection-only or validate-only. | `simulation/carla_adapter/adapter.py`, `simulation/sumo_adapter/adapter.py` | Users may assume these actually simulate. | Keep honest "not available" behaviour, add fixture tests and explicit skipped integration tests gated on env/package, document installs. |
| P1-5 | No frontend automated tests. | `frontend/package.json` only lint/typecheck/build | Regressions in all dashboard pages go undetected. | Vitest+RTL unit tests and Playwright E2E for the required pages; run what the environment allows and report honestly. |
| P1-6 | Reproducibility re-run ignores some stored configuration (dt, time_limit default) and only checks hash. | `run_service.py:246-301` | Historical reproduction can drift if defaults change. | Persist full config (including dt + source version) and compare config fingerprints as well as hash. |
| P1-7 | No source/app version captured in evidence or runs. | `evidence.py:14` `APP_VERSION` unused in body except generator string | Cannot correlate evidence to code version. | Add `source_version` (git describe/commit if available) to evidence + run config. |

### P2 — hardening

| # | Finding | Evidence | V2 action |
| --- | --- | --- | --- |
| P2-1 | SQLite-only persistence, no migrations, no FK constraints declared in DDL. | `backend/app/storage/database.py:23-150` | Add Alembic scaffolding + initial migration, FK declarations, integrity/concurrency tests, Postgres-ready connection layer and docs. |
| P2-2 | Frontend `fetch` has no timeout/abort; WebSocket has no reconnect/backoff. | `frontend/src/lib/api.ts:26-38`, telemetry hook | Add `AbortController` timeout, exponential-backoff WS reconnect with visible state. |
| P2-3 | No React error boundary; a render error blanks the whole app. | `frontend/src/App.tsx` | Add `ErrorBoundary` around routed content. |
| P2-4 | Live simulation runs in a background thread with no graceful cancellation/timeout semantics beyond stop flag. | `backend/app/services/simulation_service.py` | Keep start/stop; add explicit shutdown join + timeout; structured logs. |
| P2-5 | Safety evaluation runs after the physics step (one-tick actuation delay for emergency). | `backend/app/simulator/runtime.py:173-180` | Document as a known property; add a pre-step independent guard test so the delay is bounded and asserted, not silent. |
| P2-6 | CI lacks frontend unit/E2E, migration and evidence-integrity jobs. | `.github/workflows/*.yml` | Add jobs + artifact upload; keep Windows workflow. |
| P2-7 | No Docker Compose for a reproducible local stack. | repo root | Add `docker-compose.yml` + Dockerfiles. |

### P3 — track only

| # | Finding | Note |
| --- | --- | --- |
| P3-1 | No charting library; charts are hand-rolled SVG. | Adequate; keep dependency-light. |
| P3-2 | Duplicate scenario/status translation keys in places. | Cosmetic. |
| P3-3 | Some services use raw SQL strings inline. | Acceptable; repositories centralise most access. |

## Safety boundary (unchanged, enforced in code and docs)

- Simulation-only. No CAN/OBD-II/ECU/actuator interfaces, no ROS 2 control
  bridge to hardware, no real-road deployment. All vehicle profiles are virtual.
- Simulator results are never presented as proof of real-world safety. This is
  re-asserted in evidence packages and the UI footer.

## V2 exit criteria for P0/P1

- [x] Validated configurable `dt`, propagated into perception.
- [x] Evidence manifest + SHA-256 checksums + verification API + schema check.
- [x] Multi-seed benchmark with distributions, CIs, failure taxonomy, baseline compare.
- [x] Typed AI interfaces and demo/validated separation.
- [x] Adapter honesty + fixture/skipped tests + install docs.
- [x] Frontend automated tests (unit + E2E) where the environment permits.
## V2 verification snapshot (2026-11-29, local Windows 10)

Measured on the working tree after all V2 changes; commands run from the repository root.

| Check | Command | Result |
| --- | --- | --- |
| Backend suite | `backend/.venv/Scripts/python -m pytest backend/tests -q` | **110 passed, 3 skipped** (CARLA, SUMO, PostgreSQL opt-in) |
| Ruff lint | `ruff check backend simulation scripts` | **clean** |
| Ruff format | `ruff format --check backend simulation scripts` | **clean (89 files)** |
| Frontend unit | `cd frontend && npm test` | **28 passed / 6 files** |
| Frontend build | `cd frontend && npm run build` | **tsc clean, Vite build OK** |
| Browser E2E | `cd frontend && npm run test:e2e` | **15 passed** (Edge, isolated 5174/8101 stack) |
| Evidence validator | `python scripts/verify_evidence.py --self-test` | **verified** (manifest + 3 files) |
| Profiler | `python scripts/profile_simulation.py --repeat 2` | ~829 ticks/s, ~83× real-time (scn_highway) |
| Docker | `docker compose config` / `docker build` | **skipped** — Docker not installed in this environment |
| Live CARLA/SUMO | opt-in tests | **skipped** — no simulator server/binary installed |
| PostgreSQL integration | opt-in test | **skipped** — no PostgreSQL server configured |

Untested claims are not marked as passed. The Docker assets are authored but unbuilt here,
and optional simulator adapters remain detection-only.
