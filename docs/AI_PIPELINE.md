# AI Pipeline

The pipeline is a transparent, rule-based baseline built to exercise the full
perception → prediction → planning → control loop inside the simulator. It makes no
computer-vision accuracy claim and ships no trained weights.

## Perception

`backend/app/perception/`

- **Sensor model** (`engine.py`): converts snapshot actors into detections constrained by
  camera/lidar range, field of view, visibility and sensor health.
- **Modes**:
  - `ground_truth` — passthrough of simulated actor poses inside sensor range. This is not
    computer vision and is labelled as ground truth in every frame.
  - `demo_perception` — deterministic, seed-based noise and misses to exercise downstream
    logic. Labelled as a demonstration only.
- **Sensor failure** (`sensor_health`) can disable or degrade a channel; the safety monitor
  treats a failed camera as an emergency condition.
- **Environment snapshot** (`environment.py`): road centreline ahead, signals, signs and
  object counts.
- **Tracking** (`tracking.py`): greedy nearest-neighbour association with a 3 m gate,
  constant-velocity prediction, confidence growth on hits and decay on misses, and deletion
  after five consecutive misses.
- **CV interface** (`cv_interface.py`): documents how an external detector (for example
  YOLO) would be attached. The optional model is registered as `unavailable` because its
  runtime is not installed.

## Prediction

`backend/app/prediction/engine.py`

- 2 s horizon at 0.5 s steps.
- Constant-velocity ego future along the route.
- Per-track future points with uncertainty that grows with horizon and reduced visibility.
- Route-corridor conflict scoring: tracks within 4 m lateral, between −1 m and 60 m ahead of
  the ego are scored by minimum separation; conflicts below 2.5 m are reported.
- `max_risk` and `unsafe` (risk ≥ 0.6) feed planning and the dashboard.

This is a baseline, not a learned predictor. Uncertainty numbers are synthetic model outputs,
not calibrated statistical guarantees.

## Planning

`backend/app/planning/planner.py`

Deterministic lane-graph planner. Inputs: raw snapshot, route, map data, tracks, prediction,
profile and emergency/degraded flags. Behaviours:

- follow the route with curvature-aware speed caps,
- stop for red/yellow signals at the stop line,
- follow or stop for obstacles and pedestrians in the path,
- enforce a weather-dependent speed cap,
- creep to the route end,
- enter a safe stop when the safety monitor requests an emergency,
- degrade gracefully when perception is unavailable.

The plan contains target speed, target point, reason and debug data, which the dashboard
shows. Planning never mutates safety state.

## Control

`backend/app/control/controller.py`

- Longitudinal PID to target speed with profile acceleration/deceleration limits.
- Lateral pure pursuit to the planned target point.
- Emergency flag forces maximum deceleration.
- Commands are clamped by the virtual vehicle profile.

## Evaluation coupling

The evaluator observes post-step state, safety results, prediction conflicts and AI latency.
It does not feed back into control; evaluation and safety are observers, never actuators.

## Model registry

`ai/model_registry/registry.json` lists the baseline stack and component versions with
honest status: `validated_in_simulation`, `demonstration` or `unavailable`. The API exposes
the registry at `/api/models`. Adding a trained model requires a registry entry, a defined
input/output contract and simulation validation evidence — real-world claims are out of scope.

## Extension contract

An external perception model must accept a simulated sensor frame (camera/lidar placeholder)
and return detections with `x`, `y`, `kind`, `speed`, `heading`, `length`, `width` and
`distance`. The pipeline then uses the same tracker, predictor, planner and controller. No
extension point may connect to real vehicle hardware.