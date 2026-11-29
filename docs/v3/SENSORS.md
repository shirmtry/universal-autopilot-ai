# V3 sensors, perception and synchronization

All sensor code is simulation-only. Decoders accept CARLA buffer formats but do not
import the `carla` package, so they run and are tested offline. In the local simulator
there is **no camera renderer**: camera observations are `NOT_INSTALLED` and only LiDAR
is live.

## Sensor contract (`contracts.py`)

| Field | Meaning |
| --- | --- |
| `sensor_id` / `sensor_type` | `camera_rgb`, `camera_depth`, `camera_semantic`, `camera_instance`, `lidar`, `lidar_semantic` |
| `frame_id` | Simulation frame the observation belongs to |
| `simulation_timestamp` / `capture_timestamp` | Simulator time and decoder time |
| `coordinate_frame` | `ego` by default (x forward, y left, z up) |
| `calibration_id` | Named calibration record (`calib_default`, `calib_local_lidar_only`) |
| `payload_reference` | Dataset path when raw buffers are stored |
| `source` | `carla_live`, `local_simulation`, or `fixture` |

`source` is always present so the dashboard can never present fixture data as live CARLA.

## Decoders (`sensors.py`)

- `decode_bgra_to_rgb` — CARLA RGB camera BGRA → packed RGB.
- `decode_depth_bgra` — 24-bit BGRA depth → metres.
- `decode_semantic_tags` / instance images — per-pixel tag tuples.
- `decode_lidar_points` / `encode_lidar_points` — float32 `x, y, z, intensity`, with
  big-endian handling.
- `filter_points` — drops non-finite, negative-intensity, out-of-range and ground points.
- `downsample_points` — deterministic stride sampling to bound WebSocket payloads.
- `SensorDatasetWriter` — stores raw payloads under a byte budget; exceeding it raises
  `DatasetLimitExceeded` instead of silently truncating.

## Synthetic LiDAR in the local simulator

`pipeline.synthesize_lidar_points` generates a deterministic cloud from simulator actor
geometry:

- 90 ground returns on concentric rings below the ego ground plane (`z = -1.65`), so the
  ground filter has real points to remove.
- Actor returns trace each actor bounding-box perimeter (long edges, end points) at
  `z = 0.35` and `z = 1.15`, transformed into the ego frame.
- Points beyond the 80 m perception range are dropped.

The result is labelled `local_simulation`. It is a geometric approximation of a LiDAR
scan, **not** a ray-traced CARLA LiDAR return, and the UI says so.

## Perception and tracking

- Voxel clustering: `cell_size = 1.5 m`, `min_points = 3`, max range `80 m`; clusters
  report centroid, extent, point count, confidence and label.
- Ground truth is used **only** for evaluation (precision, recall, mean error). Cluster
  labels come from cluster geometry, never from actor truth.
- `ObjectTracker` maintains constant-velocity tracks with hits/misses/age and reports
  `speed_mps`; tracks feed the 3D view, LiDAR view and planning.
- Model status is `DEMONSTRATION`: an algorithmic baseline, not a trained network.

## Synchronization (`SensorSynchronizer`)

Defaults: `timestamp_tolerance_s = 0.05`, `sensor_timeout_s = 1.0`,
`camera_sensor_id = camera_rgb_front`, `lidar_sensor_id = lidar_top`.

States: `synced`, `single_sensor`, `pending`, `missing_camera`, `missing_lidar`,
`timestamp_mismatch`, `duplicate`, `out_of_order`, `stale`, `disconnected`.

Local V3 sessions construct the synchronizer with `require_camera=False`; frames are
accepted immediately and reported as `single_sensor` — the platform never claims a
camera and LiDAR were synchronized when no camera exists.

The `v3-lidar-dropout` scenario drives `mark_disconnected("lidar")` and recovery, so the
API, dashboard and safety monitor all exercise the degraded path. See
`backend/tests/test_v3_pipeline.py` and `backend/tests/test_v3_sensors.py`.

## Fusion

`centroid_in_bbox_v1` associates LiDAR cluster centroids with camera detections (when
both sensors exist). In a LiDAR-only session every object is reported as `lidar_only`;
`fused` and `camera_only` counts stay zero. Fixture tests cover the fused and
camera-only branches with synthetic camera detections explicitly labelled `fixture`.

Camera frames are never produced by feeding ground truth into a detector. See
[../SAFETY.md](../SAFETY.md).