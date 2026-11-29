# Dedicated CARLA environment (simulation-only)

The backend virtual environment must not receive the CARLA client. Use this
directory for an isolated environment that matches the installed server
release (CARLA 1.0 / Unreal Engine 5.8).

```bash
python -m venv simulation/carla_env/.venv
source simulation/carla_env/.venv/bin/activate        # Windows: .venv\Scripts\activate
python -m pip install --upgrade pip
python -m pip install -r simulation/carla/requirements.txt
```

Then install the official CARLA 1.0 client wheel that ships with the release
downloaded from https://carla-ue5.readthedocs.io/en/latest/download/ — the
wheel version must match the server exactly. CARLA 0.9.x wheels are not
compatible with a 1.0 server and are rejected by the version gate.

This directory stays out of source control except for this file. The backend
never imports `carla` at startup; it is imported only when a live connection
is explicitly requested.