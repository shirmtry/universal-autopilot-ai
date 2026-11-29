# V3 evidence package (`V3_EVIDENCE`)

Every V3 session writes a tamper-evident evidence package when it finalizes. The package
is a directory under `reports/v3/{run_id}/` (or `UAA_REPORTS_DIR/v3/{run_id}/`), the same
layout used by the local smoke test and the dashboard's **Verify evidence** action.

## Files

| File | Contents |
| --- | --- |
| `manifest.json` | Schema marker, required-file list, per-file SHA-256/size entries, and `manifest_sha256` (self-checksum over the file entries) |
| `checksums.json` | Name → SHA-256 map for every payload file |
| `evidence.json` | Run metadata: scenario, map, profile, model, seed, timestamps, status, `source: local_simulation`, `sensor_mode: lidar_only`, perception model description, simulation config, outcome/success, safety boundary |
| `metrics.json` | V2 run metrics merged with V3 diagnostics (`v3_frames_processed`, `v3_points_total/mean`, `v3_clusters_*`, `v3_fused_objects_total`, `v3_evaluation_precision/recall_mean`, `v3_evaluation_mean_error_m`, `v3_sync_errors`, safety event counts) |
| `metrics.csv` | Flat `name,value` export of `metrics.json` |
| `events.csv` | Safety/evaluation events, one row per event |
| `sensor_summary.json` | LiDAR-only mode, synthetic-cloud note, point totals, LiDAR/camera model descriptions, synchronizer stats and the last 50 sync errors |

## Verification (`verify_v3_evidence`)

The verifier:

1. requires `manifest.json` and checks `schema == "V3_EVIDENCE"`;
2. checks every required file is listed in the manifest;
3. recomputes `manifest_sha256` from the sorted file entries (self-checksum);
4. recomputes SHA-256 for each payload and compares it to both `manifest.json` and
   `checksums.json`;
5. reports missing files, mismatches and schema violations separately.

A package is valid only when both `errors` and `schema_errors` are empty. Finalization
runs the verifier immediately and stores the result as `verification` on the evidence
record, so the API never reports a package as written-but-unverified.

## API

- `GET /api/v3/sessions/{session_id}/evidence` — path, files, `manifest_sha256`,
  verification result. Returns `409` if the session is still running.
- `GET /api/v3/evidence/{run_id}` — verify a package on disk.
- `POST /api/v3/evidence/{run_id}/verify` — re-verify on demand.

The System Health page accepts `?run={run_id}` and shows the verification report.

## Tamper test

`scripts/v3_smoke.py` performs the full path in CI:

1. start a LiDAR-only session (`real_time=false`, 5 s limit);
2. wait for at least three frames and check `source` / `sensor_mode` / camera status;
3. stop the session and confirm the evidence package verifies;
4. copy the package, edit `metrics.json`, and confirm verification rejects the copy with
   `sha256 mismatch for metrics.json`.

`backend/tests/test_v3_evidence.py` covers the same rejection cases (tampered payload,
missing manifest, missing file, wrong schema) plus the happy path.

## Honesty notes

`sensor_summary.json` explicitly states that LiDAR points are synthesized from simulator
actor geometry and that no CARLA capture or camera stream exists. Evidence files never
contain placeholder imagery presented as real sensor data.