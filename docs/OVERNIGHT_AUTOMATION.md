# Overnight automation

The overnight pipeline runs the V3.1 backend, frontend, fixture simulation,
sensor, AI-contract, evidence and security checks on GitHub-hosted runners and
publishes one report the next morning. CARLA live capture is a separate,
GPU-gated workflow.

## Workflows

| Workflow | Trigger | Runner | Purpose |
| --- | --- | --- | --- |
| `overnight-validation.yml` | `workflow_dispatch`, nightly `0 16 * * *` UTC, PR label `run-overnight` | `ubuntu-latest` | Orchestrator, job summary and final report |
| `overnight-backend.yml` | called | `ubuntu-latest` | pytest + JUnit, Ruff, Ruff format |
| `overnight-frontend.yml` | called | `ubuntu-latest` | ESLint, TypeScript, build, Vitest, Playwright screenshots |
| `overnight-simulation.yml` | called | `ubuntu-latest` | Hardware preflight, fixture vehicle/sensors/AI |
| `overnight-evidence.yml` | called | `ubuntu-latest` | SHA-256 manifest, evidence verification, secret scan |
| `carla-live-validation.yml` | manual only | `self-hosted, carla, gpu, linux, x64` | Real CARLA RGB/LiDAR capture |

## Nightly schedule

`0 16 * * *` UTC is 23:00 in Vietnam (Asia/Ho_Chi_Minh, UTC+7). GitHub only
runs scheduled workflows that exist on the repository's **default branch**.
`workflow_dispatch` has the same registration requirement: the API returns
`404 workflow not found on the default branch` until the file is merged.
Before that happens, the pipeline can still be executed on a pull request by
adding the `run-overnight` label (the `pull_request: [labeled]` trigger).
Other labels are ignored, so unrelated label changes do not start a run.

The concurrency group `overnight-validation-<ref>` with
`cancel-in-progress: false` prevents duplicate nightly runs; a new night waits
for the previous one instead of cancelling it.

## Execution levels

`scripts/ci/hardware_preflight.py` writes `reports/overnight/hardware.json`:

- `LEVEL_A_CARLA_LIVE_READY` — CARLA client installed, server reachable,
  >= 4 GB VRAM (or an explicit external-host override).
- `LEVEL_B_LIMITED_SIMULATION` — a GPU is present but no complete CARLA pair.
- `LEVEL_C_FIXTURE_DEVELOPMENT` — no CARLA, no compatible GPU.

The script never installs CARLA, downloads assets, compiles Unreal Engine,
starts a server or renders with a GPU. GitHub-hosted runners are expected to be
LEVEL_C; the pipeline then runs all software and fixture checks and reports
CARLA live as `BLOCKED`.

## CARLA live gate

`carla-live-validation.yml` requires:

1. A self-hosted runner labelled `self-hosted`, `carla`, `gpu`, `linux`, `x64`.
2. Repository variable `CARLA_LIVE_ENABLED=true`.
3. `LEVEL_A_CARLA_LIVE_READY` from the preflight.
4. A manual dispatch with `confirm_live` (or a caller that explicitly opts in).

Do **not** dispatch it when no such runner is registered: GitHub queues
self-hosted jobs until a matching runner appears. The nightly orchestrator
never dispatches it automatically, so a missing GPU runner cannot create an
endless queued job.

## Statuses and honesty rules

- Allowed statuses: `PASS`, `FAIL`, `BLOCKED`, `SKIPPED`, `NOT_IMPLEMENTED`.
- A skipped or blocked result is never converted to `PASS`.
- Fixture runs are labelled `FIXTURE_VIRTUAL_VEHICLE_TEST` and
  `FIXTURE_SENSOR_VALIDATION`; they are never presented as CARLA live.
- `AI_CLOSED_LOOP_PASS` is only possible when the project controller completes
  a real CARLA live scenario. Without weights the report shows
  `MODEL_NOT_INSTALLED`; without a live run it shows `BLOCKED`.
- If backend, frontend, Playwright, fixture sensors, safety or evidence fail,
  the orchestrator job fails even though the report is still uploaded.

## Artifacts

| Artifact | Contents | Retention |
| --- | --- | --- |
| `HUYTKING-OVERNIGHT-REPORT` | `FINAL_REPORT.md`, `summary.json`, all result JSONs | 7 days |
| `HUYTKING-BACKEND-RESULTS` | `backend-test-results.xml`, `backend-summary.json` | 7 days |
| `HUYTKING-FRONTEND-RESULTS` | `frontend-test-results.xml`, `playwright-results/`, `screenshots/` | 7 days |
| `HUYTKING-SIMULATION-EVIDENCE` | `simulation-results.json`, `sensor-results.json`, `ai-results.json`, `hardware.json` | 7 days |
| `HUYTKING-CARLA-LIVE-EVIDENCE` | live captures and SHA-256 entries (only when the GPU gate runs) | 7 days |

The pipeline never uploads `.env`, secrets, tokens, private keys, unrestricted
user data or unfiltered datasets. Generated binaries stay out of git.

## Local reproduction

```bash
python scripts/ci/hardware_preflight.py --print
python scripts/ci/virtual_vehicle_validation.py --print
python scripts/ci/sensor_validation.py --print
python scripts/ci/ai_validation.py --print
python scripts/ci/evidence_check.py --print
python scripts/ci/secret_scan.py --print
python scripts/ci/generate_overnight_report.py
python scripts/ci/check_status.py reports/overnight/summary.json --allow-conditional-blocked
```

Outputs land in `reports/overnight/` (git-ignored). Screenshots from Playwright
land in `frontend/screenshots/` (also git-ignored).