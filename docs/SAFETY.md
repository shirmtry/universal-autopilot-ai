# Safety Boundary

## Absolute prohibitions

Universal Autopilot AI **never**:

- connects to or controls real vehicle actuators;
- sends steering, throttle, braking or gear commands to real vehicles;
- writes to CAN, OBD-II, vehicle ECUs or automotive control networks;
- connects ROS 2 control topics to real vehicle hardware;
- provides automatic real-road deployment functionality;
- presents simulator performance as proof of real-world safety;
- claims compatibility with every (or any) real vehicle.

These are architectural constraints, not configuration flags. The repository contains no
vehicle bus client, no actuator driver and no deployment path. Every response and evidence
file restates the simulation-only boundary.

## Terminology

- **Virtual vehicle** — a JSON specification used by the local simulator. It is not a model
  of a specific real product.
- **Simulated sensor** — a synthetic generator gated by range, field of view, visibility and
  health. It is not a physical sensor and no CV accuracy is claimed.
- **Simulation result** — an observation inside a synthetic world; it cannot be transferred to
  real-road safety claims.
- **Emergency stop** — a simulation-only command that brakes the virtual ego and ends the run.

## Independent safety monitor

Location: `backend/app/safety/monitor.py`.

Inputs are raw and untrusted from the AI's perspective:

- post-step ego pose, heading, speed, lane and route progress,
- raw actor poses, speeds, dimensions and lane ids,
- simulator collision results and lane-overrun checks,
- map signal phases for the lane the ego just left,
- sensor health,
- telemetry gap.

Rules:

| Rule | Severity | Emergency | Trigger |
| --- | --- | --- | --- |
| `collision` | critical | latched | Simulator reports an OBB collision |
| `imminent_collision` | critical | transient | Raw forward gap and TTC require deceleration above 60% of service braking |
| `lane_boundary_violation` | major | no | Lateral overshoot above tolerance while moving |
| `road_departure` | critical | latched | Outside map bounds or large lateral offset |
| `invalid_simulation_state` | critical | latched | Non-finite pose, negative speed or speed above profile limit |
| `sensor_failure` | warning | camera → transient | Enabled sensor reports unhealthy |
| `missing_telemetry` | critical | latched | Telemetry gap above 1 s |
| `unsafe_spacing` | warning | no | Same-lane gap below threshold with slower lead |
| `signal_crossed` | info | no | Ego crosses a signalised stop line |
| `red_light_violation` | critical | latched | Crossing on red |
| `yellow_light_crossing` | warning | no | Crossing on yellow |
| `simulation_timeout` | major | no | Scenario time limit reached (reported once) |
| `emergency_stop` | critical | yes | Aggregate event when a new emergency begins |

Design properties:

- Cooldowns prevent event storms but never suppress the first occurrence.
- Latched reasons persist until the run ends, and a stationary hold finalizes the run.
- The monitor cannot be disabled by the AI stack; it is called after every world step.
- Events are persisted to `safety_events` and included in evidence.
- Tests fabricate raw snapshots to prove each rule independently.

## Defence in depth

- Session isolation prevents control calls without the active session id.
- Overrides are validated before the runtime starts.
- Invalid runs are persisted with status `failed` and an error summary rather than silently
  disappearing.
- Reproducibility mismatches are reported, not hidden.
- Reports and evidence stay outside source control.

## Operator responsibilities

Use this platform for research, education and simulation testing only. Do not reuse its
outputs as safety certification for any real system. If you extend the project, preserve the
boundary and add adversarial tests for every new safety-relevant behaviour.