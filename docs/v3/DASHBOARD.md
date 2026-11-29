# V3 dashboard

Five new routes join the existing V2 pages. All of them read live data from `/api/v3`;
there are no mock frames in the UI.

| Route | Page | What it shows |
| --- | --- | --- |
| `/simulator/3d` | 3D simulator | Three.js scene of ego, actors, lane geometry, chase/top cameras, perception/evaluation/safety rails |
| `/simulator/lidar` | LiDAR point cloud | Top-down ego-frame canvas, clusters, tracks, dropout banner, sensor health, models |
| `/simulator/fusion` | Camera–LiDAR fusion | Fused-object table with `fused` / `lidar_only` / `camera_only` badges, association metrics, calibration |
| `/simulator/camera` | Camera view | Explicit "Camera feed unavailable" panel — **no fabricated image** |
| `/system-health` | System health | `/api/v3/status`, `/system/status`, `/health`, capability matrix, models, evidence verification (`?run=`) |

Navigation groups these under **3D & sensors** (before the research group) and keeps the
V2 simulator at `/simulator` unchanged.

## Session control (`V3SessionBar`)

- Fetches `/api/v3/scenarios` and defaults to `scn_v3_multi_actor_tracking`; only `v3`
  tagged scenarios appear in the picker.
- Start/pause/resume/stop/reset call the V3 session endpoints. A single active session is
  enforced by the backend (`409` with the active id).
- On terminal status the bar shows a **Verify evidence** link to
  `/system-health?run={run_id}`.
- Persistent badges: `LiDAR-only` and `Not CARLA`, so a local run can never be mistaken
  for a CARLA render.

## Live data flow

`V3SessionProvider` stores the adopted session id in
`localStorage["universal-autopilot-ai.v3.session"]`, polls status every 800 ms while
active (2500 ms after an error) and fetches `frame`, `sensors` and `telemetry` in
parallel. Polling stops on terminal states. The provider is mounted in `main.tsx`
alongside the V2 telemetry provider.

The WebSocket URLs (`/ws/v3/{simulation,sensors,telemetry}/{session_id}`) are exposed
through `v3SocketUrl()` for future streaming; the current UI polls the REST snapshots so
it also works behind simple proxies.

## Honesty in the UI

- 3D scene header carries `source: local_simulation` and `Not a CARLA render`.
- The ground-truth panel states that truth is used for the 3D view and evaluation only.
- The LiDAR page notes the cloud is synthesized from actor geometry, not a CARLA capture.
- The camera page contains a `role="img"` placeholder with the text "Camera feed
  unavailable" and a `NOT_INSTALLED` badge; tests assert there is no `<img>` element.
- The fusion page shows `lidar_only` counts in live sessions and never implies a camera
  contributed.
- System Health derives every capability from `/api/v3/status` at request time.

## Internationalisation

New keys live under `nav.*` and `v3.*` in `src/i18n.tsx`, in both English and Vietnamese.
The scenario subtitle no longer hardcodes a scenario count.

## Tests

- `frontend/src/pages/SimulatorCamera.test.tsx` proves the camera page renders the
  unavailable state, the honesty constraints and no image element.
- `frontend/e2e/routes.spec.ts` visits every route (new pages included) and checks there
  are no page errors.
- `frontend/e2e/v3-session.spec.ts` starts a real local session through the API, renders
  the 3D scene and LiDAR canvas, and checks the frame is `local_simulation` /
  `lidar_only`.