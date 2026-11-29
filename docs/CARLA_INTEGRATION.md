# CARLA Integration (optional, simulation-only)

CARLA is an **optional external simulator**. The local deterministic simulator is the
default backend and the only one that executes the AI closed loop today. The CARLA
adapter detects whether CARLA is installed and whether a server is reachable; it never
claims availability without a successful check and never touches a real vehicle.

## Current capability (honest status)

| Capability | Status |
| --- | --- |
| Detect Python package (`carla`) | Implemented, golden-output tested |
| TCP probe of `CARLA_HOST:CARLA_PORT` | Implemented, tested with fixtures |
| `connect()` opens a real client, reads map and client version | Implemented, fixture-tested; live check is an opt-in skipped test |
| Drive the AI stack inside CARLA | **Not implemented** — no scenario execution, no sensor bridge |
| Real-vehicle control | **Never** — no actuator, CAN, OBD-II or ECU code exists |

`GET /api/simulators` reports `available`, `package_installed`, `server_reachable`,
`reason`, `supported_versions` and `real_vehicle_control: false`.

## Install

1. Install a CARLA server release matching one of the supported client versions
   (`0.9.13`–`0.9.16`) from the official CARLA releases page.
2. Install the Python client in the backend virtual environment. The client version must
   match the server version:

   ```bash
   backend/.venv/Scripts/python -m pip install carla==0.9.15   # Windows
   backend/.venv/bin/python -m pip install carla==0.9.15       # Linux/macOS
   ```

3. Start the server (low quality is enough for the connectivity check):

   ```bash
   ./CarlaUE4.sh -quality-level=Low          # Linux
   CarlaUE4.exe -quality-level=Low           # Windows
   ```

4. Point the adapter at the server when it is not on the defaults:

   ```bash
   export CARLA_HOST=127.0.0.1
   export CARLA_PORT=2000
   export UAA_ENABLE_CARLA_PROBE=true
   ```

5. Verify:

   ```bash
   curl http://127.0.0.1:8000/api/simulators
   ```

   `available` must only become `true` once the server is actually reachable.

## Library usage

```python
from simulation.carla_adapter import CarlaAdapter

adapter = CarlaAdapter(host="127.0.0.1", port=2000)
status = adapter.detect()
print(status.to_dict())
if status.available:
    info = adapter.connect(timeout_s=5.0)
    print(info["map"], info["status"]["version"])
    adapter.disconnect()
```

`connect()` raises `RuntimeError` when the package or server is missing; nothing is
reported as connected speculatively.

## Tests

```bash
backend/.venv/Scripts/python -m pytest backend/tests/test_adapters.py -q
```

- Fixture tests (always run) cover missing package, unreachable server, reachable server,
  `connect()` success through an injected fake `carla` module, and the safety flags.
- The live connection test is skipped unless explicitly enabled:

  ```bash
  UAA_TEST_CARLA=1 backend/.venv/Scripts/python -m pytest backend/tests/test_adapters.py -q
  ```

CI installs neither CARLA nor a GPU; the live test therefore reports **SKIPPED**, which is
the honest result.

## Limitations

- No scenario execution, sensor bridge, traffic bridge or replay in CARLA yet.
- Version compatibility is a detection list, not a verified matrix; only the versions
  listed in `SUPPORTED_CARLA_VERSIONS` are probed.
- CARLA results would still be simulation results. They would never be evidence of
  real-road safety.