# V3 architecture

V3 adds a sensor/perception lane beside the existing V2 simulator. The V2 endpoints and
pages are unchanged; `/api/v3` and `/ws/v3/*` are additive.

## Layers

```
scenario JSON ──► runtime (V2 local simulator)
                        │  tick() -> world state
                        ▼
              V3PerceptionPipeline
     ┌──────────────────┼───────────────────┐
     │                  │                   │
synthesize LiDAR   SensorSynchronizer   safety/evaluation
     │                  │                   │
     ▼                  ▼                   ▼
 cluster (voxel) → tracker (von Mises) → fusion (LiDAR-only)
     │                  │                   │
     └──────────► V3SimulationFrame ◄──────┘
                        │
        ┌───────────────┼────────────────┐
        ▼               ▼                ▼
   REST /frame     WS simulation    evidence files
```

## Module map (`backend/app/v3`)

| Module | Responsibility |
| --- | --- |
| `contracts.py` | Frozen dataclasses/enums: observations, detections, clusters, tracks, fused objects, model status |
| `sensors.py` | CARLA buffer decoders (BGRA, depth, semantic, float32 LiDAR), frame synchronizer, dataset writer |
| `pipeline.py` | Synthetic LiDAR from actor geometry, voxel clustering, tracking, LiDAR-only fusion, evaluation |
| `perception.py` | Voxel clusterer and constant-velocity tracker |
| `planning.py` | Prediction/planning/control upgrades used by V3 frames |
| `safety.py` | Independent `SafetyMonitorV3` (see SAFETY.md) |
| `orchestrator.py` | `V3SessionService`, one worker thread per session, frames, streams, finalization |
| `evidence.py` | `V3_EVIDENCE` package writer and verifier |
| `benchmark.py` | Multi-seed `V3_BENCHMARK` runner and report store |
| `router.py` | `/api/v3` endpoints |
| `ws.py` | `/ws/v3/{simulation,sensors,telemetry}/{session_id}` |
| `streams.py` | Bounded per-subscriber queues |

Frontend modules: `src/hooks/v3Session.tsx` (session context and polling),
`src/components/{Scene3D,LidarCanvas,V3SessionBar}.tsx`, `src/pages/Simulator{3D,Lidar,Fusion,Camera}.tsx`,
`src/pages/SystemHealth.tsx`, types in `src/types_v3.ts`.

## Session lifecycle

1. `POST /api/v3/sessions/start` validates the scenario, profile and model, then creates
   a `V3Session` with a `v3sim_*` session id and `v3run_*` run id.
2. A daemon worker thread ticks the runtime. `real_time=true` paces ticks to `dt`;
   benchmarks use `real_time=false` for headless speed.
3. Each tick goes through `V3PerceptionPipeline.process`, producing a
   `V3SimulationFrame`. The service stores the latest simulation/sensors/telemetry
   payloads and publishes them to WebSocket subscribers.
4. Only one session may be `running` or `paused` at a time; starting another returns
   `409` with the active session id.
5. On stop/completion/failure the session is finalized once: metrics are collected,
   evidence is written and verified, and the terminal status is published.

## Frame contract (`GET /sessions/{id}/frame`)

Key fields: `session_id`, `run_id`, `scenario_id`, `scenario_name`, `map_id`, `seed`,
`frame_id`, `sim_time`, `tick`, `source` (`local_simulation`), `sensor_mode`
(`lidar_only`), `ego`, `actors`, `ground_truth {available, usage}`, `lidar {point_count,
points}`, `camera {available, model_status, used_for_detection: false}`, `sensor_health`,
`sync {state, mode}`, `clusters`, `tracks`, `fusion`, `evaluation`, `prediction`,
`planning`, `control`, `safety`, `models`, `safety_boundary`.

`sensors` is a lighter payload with the downsampled streaming cloud and clusters;
`telemetry` carries ego motion, control and safety summaries. The 3D and LiDAR pages
read `frame` plus `sensors`; fusion and camera pages explain unavailable inputs instead
of inventing data.

## Ground-truth boundary

Simulator ground truth is used only for **evaluation** (matching clusters to truth) and
for the 3D scene's actor boxes, which are labelled as ground truth in the UI. It is never
fed into the camera model and never reported as a camera detection. See
[../SAFETY.md](../SAFETY.md) and [SENSORS.md](SENSORS.md).