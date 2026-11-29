# SUMO Integration (optional, traffic-flow only)

SUMO is an optional **traffic-flow** simulator. The local deterministic simulator remains
the default backend. The SUMO adapter detects `traci` and a SUMO installation, and can
validate a flow file; it does not yet import flows into the AI closed loop.

## Current capability (honest status)

| Capability | Status |
| --- | --- |
| Detect Python package (`traci`) | Implemented, fixture-tested |
| Detect `SUMO_HOME` or a `sumo` binary on `PATH` | Implemented, fixture-tested |
| `load_flow(path)` validates that a flow file exists | Implemented, fixture-tested |
| Import flows and co-simulate traffic | **Not implemented** |
| Real-vehicle control | **Never** — traffic simulation only |

`GET /api/simulators` reports `package_installed`, `binary_found`, `sumo_home`, `reason`
and `real_vehicle_control: false`.

## Install

1. Install SUMO from the official packages (or a release archive) and note `SUMO_HOME`.
2. Make the SUMO binaries available:

   ```bash
   export SUMO_HOME=/opt/sumo
   export PATH="$SUMO_HOME/bin:$PATH"
   ```

3. Install the Python tools if `traci` is not already importable:

   ```bash
   backend/.venv/Scripts/python -m pip install eclipse-sumo==1.20.0   # Windows
   backend/.venv/bin/python -m pip install eclipse-sumo==1.20.0       # Linux/macOS
   ```

4. Verify detection:

   ```bash
   curl http://127.0.0.1:8000/api/simulators
   ```

## Library usage

```python
from simulation.sumo_adapter import SumoAdapter

adapter = SumoAdapter()
status = adapter.detect()
print(status.to_dict())
if status.available:
    print(adapter.load_flow("flows/example.rou.xml"))
```

Detection requires both the `traci` package and either `SUMO_HOME` or a `sumo` binary;
otherwise the adapter reports unavailable with the exact missing prerequisite.

## Tests

```bash
backend/.venv/Scripts/python -m pytest backend/tests/test_adapters.py -q
```

- Fixture tests (always run) cover missing `traci`, missing `SUMO_HOME`/binary, available
  configuration, and `load_flow` guard rails.
- The live detection test is skipped unless explicitly enabled:

  ```bash
  UAA_TEST_SUMO=1 backend/.venv/Scripts/python -m pytest backend/tests/test_adapters.py -q
  ```

## Limitations

- No flow import, no co-simulation and no route generation from SUMO scenarios yet.
- SUMO would only supply synthetic traffic. It is never a source of real-road safety
  evidence.