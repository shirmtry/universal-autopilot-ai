# V3 limitations and non-claims

These limitations are deliberate and are enforced by tests and UI labels. They are listed
so a reader cannot mistake V3 for a validated autonomous-driving stack.

## Simulation and hardware

- **CARLA live is blocked on this host.** No NVIDIA GPU, 7.9 GB RAM, 2 cores and 1 GB of
  integrated VRAM. CARLA assets were not downloaded. The adapter is exercised only
  against fixtures and a fake `carla` module.
- **SUMO is not installed.** The adapter detects its absence; no traffic co-simulation is
  claimed, and `co_simulation_supported` is always `false`.
- **No camera stream exists in the local simulator.** Camera ingestion code is tested with
  fixture buffers; the live camera model is `NOT_INSTALLED`. The dashboard shows an
  explicit unavailable panel rather than an image.
- **LiDAR is synthetic.** Points come from simulator actor bounding-box geometry, not a
  CARLA ray-traced LiDAR. They are labelled `local_simulation` everywhere.
- **No trained or validated perception model is bundled.** LiDAR clustering and tracking
  are an algorithmic `DEMONSTRATION` baseline; `TRAINED`/`VALIDATED` are unused.

## Measurement honesty

- Metrics are simulator outcomes evaluated against simulator ground truth. They say
  nothing about real-road safety, rider comfort or hardware reliability.
- Camera–LiDAR fusion is only exercised in fixture tests. Live sessions stay
  `lidar_only`; `fused` and `camera_only` counts are zero.
- Ground truth is used for evaluation and labelled 3D boxes; it is never detector input
  and is never reported as a camera detection.
- A skipped live test (CARLA/SUMO/PostgreSQL) is never counted as passed. The final
  validation report separates PASS, FAIL, SKIPPED and BLOCKED.

## Operational limits

- One active V3 session at a time; starting another returns `409`.
- The dashboard polls REST snapshots (800 ms active / 2500 ms after errors) rather than
  consuming the WebSocket streams directly. The WebSocket endpoints exist and are tested
  at the protocol level.
- V3 evidence is written at finalization only. A running session returns `409` from the
  evidence endpoint.
- Session history is in-process and pruned; only the evidence and benchmark files persist
  on disk.
- Benchmarks are capped (10 scenarios × 10 seeds, 4000 ticks per seed) to keep CI time
  bounded.
- No large generated sensor datasets are committed to Git; raw buffers stay under the
  configured dataset byte budget at runtime.

## Hard prohibitions (unchanged from V2)

The project must never connect to real vehicles, send commands to actual vehicle
actuators, interface with steering/throttle/brake/gear systems, communicate with real
automotive CAN networks, OBD-II or ECUs, connect the simulation controller to real vehicle
hardware, provide a real-road deployment workflow, or claim real-world autonomous-driving
safety. Any future change that adds such a path violates the project's core boundary.