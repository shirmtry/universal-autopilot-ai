# SUMO traffic adapter (optional, not installed)

V3 includes a SUMO/traCI adapter, but SUMO is **not installed** on this host
(`python_packages.traci = false`, `sumo = false`). The platform reports
`support_status: NOT_INSTALLED` and never pretends traffic is coming from SUMO.

## What the adapter does

`simulation/sumo_adapter/adapter.py`:

- `detect()` checks for the `traci` Python package, the `SUMO_HOME` environment
  variable and a `sumo` binary on `PATH`. Availability requires the package **and** one
  of the binary/home signals.
- `load_flow(path)` loads an offline traffic fixture only when SUMO is genuinely
  available; otherwise it raises with the detection reason.
- `connect()` opens a real traCI connection only after a successful detection.
- `status()` always reports `co_simulation_supported: false`. A CARLA↔SUMO bridge is
  deliberately not claimed until both simulators and the coupling interface are
  validated on a compatible host.

`backend/tests/test_sumo_v3_adapter.py` covers the offline fixture path and the
honest-unavailable path. The live traCI connection test in
`backend/tests/test_adapters.py` is opt-in (`UAA_TEST_SUMO`) and skips without SUMO;
skips are never counted as passes.

## API fields

`GET /api/v3/status` → `capabilities.sumo`:

| Field | Current value |
| --- | --- |
| `available` | `false` |
| `package_installed` | `false` |
| `binary_found` | `false` |
| `sumo_home` | `null` |
| `co_simulation_supported` | `false` |
| `traffic_fixtures` | `true` |
| `real_vehicle_control` | `false` |

## Enabling SUMO later

1. Install SUMO and set `SUMO_HOME`.
2. Install a matching `traci` Python package (SUMO's `tools` directory) into the backend
   virtualenv.
3. Re-run `python scripts/v3_environment_report.py` and confirm `sumo_traffic` is
   supported on the new host.
4. Run `UAA_TEST_SUMO=1 python -m pytest backend/tests/test_adapters.py -q` to verify the
   live connection.

SUMO is a traffic simulator; it has no connection to real vehicles, signals or road
infrastructure. See [../SAFETY.md](../SAFETY.md).