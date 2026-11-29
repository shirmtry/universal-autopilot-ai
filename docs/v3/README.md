# Universal Autopilot AI V3 — 3D simulation, sensors and fusion

V3 extends the V2 platform with a sensor → perception → tracking → fusion → planning
chain, a 3D dashboard, an evidence pipeline and a multi-seed benchmark. Everything in
this directory is **simulation-only**. No code path connects to a real vehicle, CAN bus,
OBD-II port, ECU or actuator.

## Honest capability status

| Capability | Status | Evidence |
| --- | --- | --- |
| Local 3D simulator (LiDAR-only) | **PASS** | `backend/tests/test_v3_*.py`, `scripts/v3_smoke.py` |
| Synthetic LiDAR perception + tracking | **PASS (demonstration baseline)** | `backend/app/v3/pipeline.py`, `perception.py` |
| Camera ingestion decoders | **PASS (fixtures only)** | `backend/tests/test_v3_sensors.py` |
| Live camera in the local simulator | **NOT_INSTALLED** | no renderer; reported by `/api/v3/status` |
| Camera–LiDAR fusion | **PASS (LiDAR-only in live sessions; fused in fixtures)** | `backend/tests/test_v3_perception.py` |
| Live CARLA 1.0 | **BLOCKED_BY_HARDWARE** | `docs/v3/environment_report.json` |
| SUMO traffic co-simulation | **NOT_INSTALLED** | adapter detects absence, never starts SUMO |
| Trained / validated perception model | **NOT_INSTALLED** | models report `DEMONSTRATION` / `NOT_INSTALLED` |

A skipped test is never counted as a pass. The CARLA and SUMO live tests skip unless the
corresponding server and `UAA_TEST_CARLA` / `UAA_TEST_SUMO` are explicitly configured.

## Documents

| Document | Contents |
| --- | --- |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Module map, session lifecycle, frame contract |
| [SENSORS.md](SENSORS.md) | Sensor contracts, decoders, synthetic LiDAR, synchronization |
| [CARLA_SETUP.md](CARLA_SETUP.md) | Hardware gate and how to enable live CARLA later |
| [SUMO.md](SUMO.md) | SUMO adapter status and activation |
| [BENCHMARK.md](BENCHMARK.md) | Multi-seed V3 benchmark schema and usage |
| [EVIDENCE.md](EVIDENCE.md) | `V3_EVIDENCE` package, checksums and tamper detection |
| [SAFETY.md](SAFETY.md) | Independent safety monitor rules and boundary |
| [DASHBOARD.md](DASHBOARD.md) | 3D / LiDAR / fusion / camera / health pages |
| [LIMITATIONS.md](LIMITATIONS.md) | What V3 deliberately does not claim |

The hardware audit that produced the gate decision is in
`docs/v3/environment_report.json`.

## Quick start (no CARLA, no SUMO)

```bash
backend/.venv/Scripts/python -m uvicorn backend.app.main:app --port 8000
cd frontend && npm run dev
```

Open `/simulator/3d`, choose a `v3` scenario and press **Start**. Frames come from the
local simulator, LiDAR points are synthesized from actor geometry, and the camera panel
stays visibly unavailable.

API surface (`/api/v3`): `status`, `models`, `scenarios`, `sessions`, `sessions/start`,
`sessions/{id}/{pause,resume,stop,reset}`, `sessions/{id}/{frame,sensors,telemetry,fusion,safety,evidence}`,
`evidence/{run_id}`, `benchmarks/run|list|get`.

WebSocket channels: `/ws/v3/simulation/{session_id}`, `/ws/v3/sensors/{session_id}`,
`/ws/v3/telemetry/{session_id}`.

## Verification commands

```bash
backend/.venv/Scripts/python -m pytest backend/tests/test_v3_*.py -q
backend/.venv/Scripts/python scripts/v3_smoke.py
cd frontend && npm test && npx playwright test
```