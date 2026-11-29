# Contributing to Universal Autopilot AI

Thank you for improving a simulation-only research platform. Contributions must preserve the
safety boundary: **no real vehicle interfaces, no CAN/OBD-II/ECU writes, no real-road
deployment features, and no claims of real-world safety from simulator results.**

## Development setup

```bash
./scripts/setup.sh          # Linux/macOS/Git Bash
./scripts/setup.ps1         # Windows PowerShell
```

The setup script creates `backend/.venv`, installs `backend/requirements.txt` and
`backend/requirements-dev.txt`, and installs frontend packages.

## Before opening a pull request

Run the same checks as CI:

```bash
backend/.venv/Scripts/python -m pytest backend/tests -q
backend/.venv/Scripts/python -m ruff check backend simulation scripts
cd frontend && npm run lint && npm run build
```

(On Linux/macOS use `backend/.venv/bin/python`.)

## Code conventions

- Python 3.11+, type hints on public functions, structured logging via the `app.*` loggers.
- Determinism is a feature: never introduce wall-clock time or unseeded randomness into the
  simulation loop. Live-mode real-time pacing is separate from simulation time.
- Keep the safety monitor independent. It must consume raw simulator state, never planner or
  perception self-reports.
- Do not fabricate metrics. Every metric must have a definition (formula, unit, period,
  source, validity) and be computable from recorded data.
- Ground-truth perception must stay labelled as ground truth; demo noise must stay labelled
  as a demonstration. Never describe either as computer-vision accuracy.
- Frontend data must come from the API. No hard-coded dashboard metrics.
- All vehicles, maps, scenarios and datasets must remain synthetic and clearly labelled.

## Adding a scenario

1. Add `simulation/scenarios/scn_<name>.json` following an existing specification.
2. Validate it loads without errors and that referenced map/profile ids exist.
3. Run it through `POST /api/scenarios/scn_<name>/run` and inspect the evidence package.
4. Add or update tests if the scenario exercises a new safety rule.

## Adding a vehicle profile

Profiles live in `simulation/vehicle_profiles/`. They describe **virtual** vehicles only.
The dashboard editor and `POST /api/vehicles` use the same validation rules
(`simulation/local_simulator/profiles.py`). Do not reference real manufacturers or imply
compatibility with a real vehicle.

## Reporting issues

Include the scenario id, seed, overrides, run id and the generated evidence files when a
simulation result looks wrong. Never attach `.env` files, credentials, private keys or
unlicensed datasets.

## Commit style

Conventional commits are used on `main`, for example:

```text
feat(simulator): add roundabout lane successor checks
fix(safety): latch imminent collision after raw-gap check
docs(api): document reproducibility endpoint
test(evaluation): cover metric definitions
```

## Safety review checklist

- [ ] No code path can transmit commands to a real vehicle or automotive network.
- [ ] New controls require an active simulation-session id.
- [ ] Safety-relevant events are recorded and surfaced to the operator.
- [ ] Results are labelled as simulation evidence.
- [ ] No secrets, datasets or generated reports are committed.