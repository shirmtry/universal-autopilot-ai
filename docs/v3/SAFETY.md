# V3 safety monitor and safety boundary

## Absolute boundary

This project is **simulation-only**. It cannot connect to, command or validate a real
vehicle. It does not write to CAN, OBD-II, ECUs or any automotive network, contains no
actuator interface and has no real-road deployment path. Simulator metrics are not proof
of real-world safety. See the root [README safety statement](../../README.md) and
[../SAFETY.md](../SAFETY.md).

## Independent monitor (`SafetyMonitorV3`)

The V3 monitor is decoupled from the planner: it consumes health, sync, telemetry and
simulator events, never the planner's own confidence. Any `critical` event latches
`emergency_active` and records the first `latched_reason`; `warning` events are recorded
but do not latch. Only the *virtual* controller is stopped.

| Rule | Severity | Trigger | Required response |
| --- | --- | --- | --- |
| `sensor_blackout` | critical | every configured sensor unhealthy | emergency simulation stop |
| `sensor_degraded` | warning | some configured sensors unhealthy | reduce speed, continue |
| `sensor_synchronization` | warning, or critical when `disconnected` | sync state outside `synced/single_sensor/pending/ok` | reject unsynchronized frames |
| `telemetry_gap` | critical | gap > `max_telemetry_gap_s` (1.0 s) | emergency simulation stop |
| `controller_timeout` | critical | no controller update > `controller_timeout_s` (0.5 s) | emergency simulation stop |
| `simulator_disconnect` | critical | session disconnected | stop; hold state |
| `collision` | critical | one or more simulated collisions | emergency simulation stop |
| `lane_invasion` | warning | simulated lane boundary invaded | correct lane keeping |
| `prediction_uncertainty` | warning | uncertainty > `prediction_uncertainty_limit_m` (3.0 m) | increase following distance |
| `invalid_trajectory` | critical | planner trajectory fails pre-execution validation | reject; emergency simulation stop |

`EmergencyStopRecorder` records trigger time, stop time, measured latency and the observed
response (`simulation_emergency_brake` or `stop_requested`), so latency is measured rather
than assumed.

## How V3 sessions use it

- Frames send LiDAR health, sync state, telemetry gap, simulated collisions and lane
  overshoot to the monitor.
- LiDAR-only sessions declare `sensor_mode: lidar_only`. The monitor receives the LiDAR
  health entry (not a fake camera entry), so the deliberate absence of a camera does not
  masquerade as a sensor fault event. When LiDAR actually goes down, the safety path
  reports `sensor_blackout` / `sensor_degraded` and the sync state moves to
  `disconnected`/`missing_lidar`, which the dashboard surfaces as a red banner.
- Events are exposed at `GET /api/v3/sessions/{id}/safety` and are copied into
  `events.csv` in the evidence package. The event list is capped
  (`v3_safety_events_truncated` records truncation) instead of growing without bound.

## Tests

`backend/tests/test_v3_safety.py` exercises every rule, warning vs critical latches, reset
behaviour, emergency-stop latency recording and fabricated fault snapshots. The
`scn_v3_lidar_dropout` scenario and `backend/tests/test_v3_pipeline.py` exercise the
degraded-sensor path end to end.

## Model honesty

The perception models are `DEMONSTRATION` (algorithmic baseline) or `NOT_INSTALLED`
(camera). Ground truth is used for evaluation and labelled 3D actor boxes only; it is
never fed into a camera detector. No model is claimed as trained or validated.