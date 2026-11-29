# Universal Autopilot AI V3 — Initial Engineering Audit

Date: 2026-11-29
Baseline: V2 (`main` @ `83dac3c2fc84be24c2686433f5d99ce86c251dc6`, 20 commits)
V3 branch: `feature/v3-carla-integration`
Author/committer: HUYTKING

> Simulation-only platform. Nothing in V3 connects to real vehicles, actuators,
> CAN/OBD-II/ECUs or ROS 2 control topics. Simulator metrics are never proof of
> real-world safety.

## 1. Baseline verification (actual commands and results)

| Check | Command | Result |
|---|---|---|
| Backend tests | `backend/.venv/Scripts/python.exe -m pytest -q` | **110 passed, 3 skipped** in 39.90 s |
| Skipped | adapter/Postgres live tests | `UAA_TEST_CARLA`, `UAA_TEST_SUMO`, `UAA_TEST_POSTGRES_URL` unset |
| Git state | `git status -sb` | clean, `main...origin/main` |
| History | `git rev-list --count HEAD` | 20 commits preserved |

The three skips are intentional opt-in live/infra tests; they are **not** counted as
passes. Frontend unit/E2E/build are re-run during Phase 22 on this branch.

## 2. Existing components and reuse decision

### Reusable as-is
- `simulation/local_simulator/*` — deterministic world, dynamics, maps, profiles,
  scenario engine. Remains the default, always-available backend.
- `backend/app/{control,planning,prediction,perception,evaluation,safety}` — V2
  closed loop. V3 upgrades interfaces instead of forking duplicates.
- `backend/app/ai/interfaces.py` — structural protocols; V3 adds sensor/fusion
  protocols alongside, keeping backward compatibility.
- `backend/app/services/*`, `backend/app/storage/*`, Alembic chain to `0003`.
- Evidence engine (`manifest.json`, per-file SHA-256, schema `EVIDENCE_REQUIRED`).
- Frontend shell, routing, telemetry context, i18n, 28 Vitest + 15 Playwright tests.

### Requires modification
- `simulation/carla_adapter/adapter.py` — detection/connect only. V3 expands into a
  full session adapter (version gate, synchronous mode, blueprints, spawn, sensors,
  actor cleanup) while keeping the honest "never claim connected without a real
  attempt" contract.
- `simulation/sumo_adapter/adapter.py` — add TraCI traffic ingestion + fixtures.
- `backend/app/main.py` — mount the V3 router and WebSockets.
- `frontend/src/App.tsx`, `Layout.tsx` — add `/simulator/3d`, `/simulator/camera`,
  `/simulator/lidar`, `/simulator/fusion`, `/system-health`.
- `frontend/package.json` — add Three.js for the 3D viewer.

### Integration gaps (V2 → V3)
1. No sensor data contracts (camera/LiDAR observation schema).
2. No frame/timestamp synchronization layer.
3. No camera↔LiDAR fusion with provenance.
4. No model-status gating (NOT_INSTALLED / DEMONSTRATION / TRAINED / VALIDATED).
5. No `/api/v3/*` typed surface or session-scoped WebSockets.
6. No live CARLA execution path; adapter cannot spawn or attach sensors.

## 3. Hardware gate (Phase 1)

Full report: `docs/v3/environment_report.json` (generated at
`reports/v3_environment_report.json`, git-ignored).

| Item | Value |
|---|---|
| OS | Windows 10.0.19045 x64 |
| CPU | Intel Core i7-5600U (2 cores / 4 threads) |
| RAM | 7.9 GB |
| GPU | Intel HD Graphics 5500 (integrated, ~1 GB shared, driver 20.19.15.5063) |
| CUDA / NVIDIA | absent |
| Disk free | 123.4 GB of 238.4 GB |
| Python | 3.12.10 (backend venv) |
| Node / npm | v24.22.1 / 11.19.1 |
| Docker | not installed |
| CARLA / SUMO / ROS 2 | not installed |

### Capability assessment
| Mode | Supported | Reason |
|---|---|---|
| A. Full CARLA graphical | **NO** | No dedicated GPU; 1 GB shared VRAM, 8 GB RAM, 2 cores. CARLA 1.0 / UE5.8 needs far more. |
| B. CARLA no-rendering | **NO** | Server still requires the full host; only sensor rendering is skipped. |
| C. CARLA sensor rendering | **NO** | RGB/LiDAR rendering requires a dedicated GPU with adequate VRAM. |
| D. Local simulator | **YES** | Pure-Python, CPU-only, deterministic. |
| E. AI inference | **CPU / algorithmic baseline** | No PyTorch/CUDA/numpy; V3 ships a labelled algorithmic baseline, not a trained net. |
| F. SUMO traffic | **NO** | `traci`/SUMO not installed. |

### Gate decision
**CARLA live integration is BLOCKED on this host.** Per the mission rules:
- No CARLA distribution is downloaded (huge disk cost, cannot run).
- The CARLA adapter is implemented and covered by fixture/contract tests.
- The local simulator stays fully operational.
- Live CARLA tests are opt-in (`UAA_TEST_CARLA=1`) and are reported as SKIPPED.
- A documented path to run live CARLA on a compatible external workstation is provided.

## 4. Version compatibility notes (CARLA 1.0)

- Target server: CARLA 1.0 on Unreal Engine 5.8.
- The adapter **reads** the server/client version at connect time and refuses to
  proceed on a major/minor mismatch (never mix 0.9.x clients with a 1.0 server).
- Python wheel ABI: CARLA wheels are CPython-version specific. The backend venv is
  Python 3.12; a compatible 1.0 wheel must be validated on the external workstation
  before live runs. CARLA dependencies stay isolated from the backend environment
  (separate venv/process), so importing V3 never requires `carla`.
- Ground truth is used only for evaluation/diagnostics, never fed into a perception
  model and relabelled as model output.

## 5. Technical risks

| Risk | Impact | Mitigation |
|---|---|---|
| No live CARLA on host | Cannot claim real sensor ingestion | Fixture-tested adapter; honest BLOCKED reporting |
| No ML weights / no torch | Cannot claim trained perception | `ModelStatus` enum + `DEMONSTRATION` baseline labelled explicitly |
| Integrated GPU | No sensor rendering | Local vector/telemetry visualisation instead of fake frames |
| Added Three.js bundle | Frontend build weight | Single dependency, code-split viewer route |
| Large sensor payloads | Memory/WS pressure | Bounded queues, server-side down-sampling, referenced files (no raw JSON streaming) |

## 6. Definition-of-done status tracking

Outcomes are separated into PASS / FAIL / SKIPPED / BLOCKED. Live CARLA and live
SUMO are BLOCKED on this host; their fixture counterparts are PASS. SKIPPED is never
counted as PASS. The final Vietnamese report enumerates every item.