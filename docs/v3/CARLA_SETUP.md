# CARLA 1.0 adapter — blocked by hardware on this host

V3 ships a CARLA 1.0 session adapter, but **live CARLA is not enabled on this
machine**. The hardware gate in `docs/v3/environment_report.json` decided:

```
carla_live_allowed: false
decision: "BLOCKED: do not download CARLA assets; use adapter fixtures and local simulator."
```

Host facts that produced that decision: Windows 10 x64, Intel i7-5600U (2 cores / 4
threads), 7.9 GB RAM, Intel HD Graphics 5500 (1 GB VRAM), no NVIDIA GPU/CUDA, no
`carla` Python package and no CARLA server. Full graphical CARLA, no-rendering mode and
sensor rendering are all marked unsupported.

## What is implemented and tested offline

`simulation/carla_adapter/adapter.py` provides two layers:

- `CarlaAdapter` (V2 probe): reports `available` only after a real package + socket
  probe; otherwise explains exactly what is missing.
- `CarlaV3Adapter` (V3): target version `1.0`, version gate (supported: 0.9.13–0.9.16,
  1.0), synchronous-mode ownership with `fixed_delta_seconds`, no-rendering flag,
  blueprint discovery, vehicle spawning, camera/LiDAR attachment with bounded queues,
  and deterministic actor cleanup on disconnect.

`backend/tests/test_carla_v3_adapter.py` drives the real adapter control flow against a
fake `carla` module: version mismatch rejection, synchronous settings ownership,
spawn failure, sensor queues, cleanup, and the honesty rule that
`real_vehicle_control` is always `false`. These tests do **not** represent a live CARLA
run and are not counted as one.

## Status exposed by the API

`GET /api/v3/status` → `capabilities.carla` and `GET /api/v3/models` include:

| Field | Current value |
| --- | --- |
| `support_status` | `BLOCKED_BY_HARDWARE` |
| `target_version` | `1.0` |
| `connected` | `false` |
| `package_installed` | `false` |
| `server_reachable` | `false` |
| `real_vehicle_control` | `false` |

`support_status` becomes `LIVE_SUPPORTED` when an operator sets `UAA_CARLA_HOST_OK` to
`1`/`true`/`yes` for a host that passed the gate. That flag only changes the advertised
support status: `connect()` still performs a real package/socket probe and raises if no
CARLA server responds, and `connected` remains `false` until that succeeds.

## Enabling live CARLA on a compatible host (future work)

1. Verify the host meets CARLA 1.0 requirements (dedicated GPU, ≥ 16 GB RAM, ≥ 6 cores;
   see the CARLA documentation).
2. Install the matching `carla` Python wheel into `backend/.venv`.
3. Start the CARLA 1.x server, then set `CARLA_HOST` / `CARLA_PORT` (defaults
   `127.0.0.1:2000`) and `UAA_CARLA_HOST_OK=1`.
4. Run the opt-in live tests with `UAA_TEST_CARLA=1`; they are skipped otherwise and a
   skipped test is never reported as passed.
5. Only then would the dashboard show `LIVE_SUPPORTED`. Camera frames would come from
   the CARLA server and would be labelled `carla_live`, not synthesized.

None of these steps are performed automatically, and this repository does not include
CARLA binaries or assets.

## Safety boundary

The adapter can only spawn and destroy **virtual** actors inside a simulator process.
It contains no actuator, CAN, OBD-II, ECU or real-vehicle interface. See
[../SAFETY.md](../SAFETY.md).