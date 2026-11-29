/* V3.1 CARLA live-validation types. Responses mirror /api/v3_1/carla exactly. */

import type { Json } from "./types";
import type { V3EvidenceVerification } from "./types_v3";

export type V31Tone = "live" | "fixture" | "ground_truth" | "blocked";

export interface V31HardwareGate {
  allowed: boolean;
  source: string;
  reason: string;
  level?: string | null;
  carla_live_allowed?: boolean;
}

export interface V31ServerStatus {
  state: string;
  package_installed: boolean;
  server_reachable: boolean;
  install_path: string | null;
  owned_process: boolean;
  hardware_gate: V31HardwareGate;
  message: string;
}

export interface V31ConnectionStatus {
  id: string;
  target_version: string;
  support_status: string;
  host: string;
  port: number;
  connected: boolean;
  server_version: string | null;
  client_version: string | null;
  map: string | null;
  synchronous_mode: boolean;
  fixed_delta_s: number | null;
  no_rendering_mode: boolean;
  actors: number;
  sensors: number;
  owns_world_settings: boolean;
  reason: string | null;
  real_vehicle_control: boolean;
  simulation_only: boolean;
  port_open: boolean;
  live_handshake: boolean;
}

export interface V31CameraConfig {
  width: number;
  height: number;
  fov: number;
}

export interface V31LidarConfig {
  channels: number;
  range_m: number;
  points_per_second: number;
  rotation_frequency: number;
  noise_stddev: number;
}

export interface V31Config {
  host: string;
  rpc_port: number;
  timeout_s: number;
  expected_version: string;
  fixed_delta_s: number;
  map: string;
  render_mode: string;
  profile: "LOW" | "STANDARD" | "HIGH" | string;
  synchronous: boolean;
  camera: V31CameraConfig;
  lidar: V31LidarConfig;
  max_traffic: number;
  simulation_only: boolean;
  real_vehicle_control: boolean;
}

export interface V31Scenario {
  id: string;
  version: string;
  title: string;
  requires_live: boolean;
  sensors: string[];
  steps: string[];
  assertions: string[];
}

export interface V31VehicleProfileSummary {
  id: string;
  name: string;
  category: string;
  length_m: number;
  width_m: number;
  height_m: number;
  mass_kg: number;
  max_speed_kmh: number;
}

export interface V31EgoVehicle {
  actor_id: number;
  blueprint_id: string | null;
  spawn_index: number | null;
  role_name: string;
  vehicle_profile: V31VehicleProfileSummary;
  simulation_only: boolean;
  real_vehicle_control: boolean;
}

export interface V31SensorMount {
  x: number;
  z: number;
}

export interface V31SensorIntrinsics {
  fx: number;
  fy: number;
  cx: number;
  cy: number;
  width?: number;
  height?: number;
  fov?: number;
  [key: string]: number | undefined;
}

export interface V31Sensor {
  sensor_id: string;
  kind: "camera" | "lidar" | string;
  handle: number | null;
  blueprint: string;
  label?: string;
  width?: number;
  height?: number;
  fov?: number;
  intrinsics?: V31SensorIntrinsics;
  spec?: V31LidarConfig;
  mount: V31SensorMount;
  parent_actor_id: number;
  attached?: boolean;
  queued?: number;
  dropped_bounded?: boolean;
  simulation_only: boolean;
}

export interface V31SyncStats {
  matched: number;
  incomplete: number;
  missing_camera: number;
  missing_lidar: number;
  late: number;
  duplicates: number;
  out_of_order: number;
  evicted: number;
}

export interface V31SyncSnapshot {
  session_id: string;
  tolerance_s: number;
  buffer_size: number;
  camera_buffer: number;
  lidar_buffer: number;
  last_resolved_frame: number;
  stats: V31SyncStats;
}

export interface V31Observation {
  session_id: string;
  simulation_frame: number;
  simulation_timestamp: number;
  camera_sensor_id: string | null;
  camera_frame: number | null;
  camera_timestamp: number | null;
  lidar_sensor_id: string | null;
  lidar_frame: number | null;
  lidar_timestamp: number | null;
  synchronization_status: "COMPLETE" | "INCOMPLETE" | "NO_FRAMES" | string;
  time_delta: number | null;
  missing_sensors: string[];
  stale_substitution: boolean;
}

export interface V31CameraSummary {
  min: number;
  max: number;
  mean: number;
  channels: number;
  [key: string]: number | string | Json;
}

export interface V31CameraFrame {
  sensor_id: string;
  kind: string;
  frame: number;
  timestamp: number;
  width: number;
  height: number;
  fov: number;
  intrinsics: V31SensorIntrinsics;
  summary: Json;
  data_source: "carla_live";
  simulation_only: boolean;
}

export interface V31LidarFrame {
  sensor_id: string;
  kind: string;
  label: string;
  frame: number;
  timestamp: number;
  point_count: number;
  rejected_points: number;
  non_ground_count: number;
  summary: Json;
  data_source: "carla_live";
  simulation_only: boolean;
}

export interface V31TelemetryFrame {
  actor_id: number;
  x: number;
  y: number;
  z: number;
  yaw: number;
  speed_mps: number;
  speed_kmh: number;
  role_name: string;
  vehicle_profile_id: string;
  simulation_only: boolean;
  session_id?: string;
  simulation_frame?: number;
  simulation_timestamp?: number;
  [key: string]: unknown;
}

export interface V31ControlStatus {
  mode: "TRAFFIC_MANAGER" | "PROJECT_AI" | string;
  session_id: string | null;
  session_state: string | null;
  commands_sent: number;
  commands_rejected: number;
  stale_rejected: number;
  emergency_latched: boolean;
  last_command: Json;
  last_rejection: string | null;
  simulation_only: boolean;
  real_vehicle_control: boolean;
}

export interface V31SafetyTrigger {
  code: string;
  detail: string;
}

export interface V31SafetyDecision {
  action: "ALLOW" | "PAUSE" | "STOP" | string;
  triggers: V31SafetyTrigger[];
  session_id: string | null;
  simulation_frame: number | null;
  evaluated_at: number;
  simulation_only: boolean;
}

export interface V31SessionEvent {
  session_id?: string;
  event: string;
  at: number;
  [key: string]: unknown;
}

export interface V31Health {
  connected: boolean;
  last_frame: number;
  stale_sensors: Record<string, number>;
  healthy: boolean;
}

export interface V31SessionStatus {
  session_id: string;
  state: "IDLE" | "RUNNING" | "PAUSED" | "STOPPED" | "ERROR" | string;
  reason: string;
  started_at: number | null;
  config: V31Config;
  connection: V31ConnectionStatus;
  vehicle: V31EgoVehicle | null;
  sensors: V31Sensor[];
  synchronization: V31SyncSnapshot | null;
  health: V31Health;
  frames_recorded: number;
  collisions: number;
  lane_invasions: number;
  last_observation: V31Observation | null;
  simulation_only: boolean;
  real_vehicle_control: boolean;
  control?: V31ControlStatus | null;
  safety?: V31SafetyDecision | null;
  latest_camera?: V31CameraFrame | null;
  latest_lidar?: V31LidarFrame | null;
  telemetry_tail?: V31TelemetryFrame[];
  events_tail?: V31SessionEvent[];
}

export interface V31Status {
  simulator: string;
  target_version: string;
  version: string;
  api_prefix: string;
  config: V31Config;
  hardware_gate: V31HardwareGate;
  live_enabled: boolean;
  server: V31ServerStatus;
  connection: V31ConnectionStatus;
  sessions: V31SessionStatus[];
  scenarios: V31Scenario[];
  perception: {
    status: string;
    model: string | null;
    uses_ground_truth: boolean;
    reason: string;
    simulation_only: boolean;
    [key: string]: unknown;
  };
  simulation_only: boolean;
  real_vehicle_control: boolean;
}

export interface V31Versions {
  expected: string;
  client_version: string | null;
  server_version: string | null;
  client_server_compatible: boolean | null;
  package_installed: boolean;
  server_reachable: boolean;
  single_generation_only: boolean;
  note: string;
}

export interface V31Maps {
  maps: string[];
  current: string | null;
}

export interface V31Vehicles {
  blueprints: Array<{ id: string; is_vehicle: boolean }>;
  ego: V31EgoVehicle[];
  simulation_only: boolean;
}

export interface V31Sensors {
  session_id: string;
  sensors: V31Sensor[];
}

export interface V31Synchronization {
  session_id: string;
  status: V31SyncSnapshot | null;
  latest: V31Observation;
}

export interface V31ValidationCheck {
  check: string;
  status: "PASS" | "FAIL" | string;
  detail: Json;
}

export interface V31ValidationReport {
  run_id: string | null;
  schema: string;
  scenario: V31Scenario;
  session_id: string;
  map: string;
  checks: V31ValidationCheck[];
  status: "PASS" | "FAIL" | string;
  acceptance_level: string;
  data_source: string;
  simulation_only: boolean;
  real_vehicle_control: boolean;
  note: string;
}

export interface V31EvidenceManifest {
  run_id: string;
  created_at: string;
  schema: string;
  required: string[];
  files: Array<{ name: string; sha256: string; bytes: number }>;
  manifest_sha256: string;
  total_bytes?: number;
  [key: string]: unknown;
}

export interface V31EvidencePack {
  run_id: string;
  schema: string;
  manifest: V31EvidenceManifest | null;
  verification: V3EvidenceVerification;
}

export interface V31ValidationRunResult {
  run_id: string;
  scenario: V31Scenario;
  frames_requested: number;
  frames_collected: number;
  duration_s: number;
  metrics: {
    frames_recorded: number;
    camera_frames_saved: number;
    lidar_sweeps_exported: number;
    synchronization: V31SyncStats;
    collisions: number;
    lane_invasions: number;
    safety_decisions: { total: number; stop: number; pause: number; allow: number };
    stop_reason: Json;
    perception: Json;
    data_source: string;
    simulation_only: boolean;
  };
  report: V31ValidationReport;
  evidence: {
    manifest: V31EvidenceManifest;
    verification: V3EvidenceVerification;
  };
}

export interface V31RunRecord {
  run_id: string;
  status: string | null;
  scenario: string | null;
  data_source: string;
  frames: { requested?: number; recorded?: number } | null;
}

export interface V31StartPayload {
  vehicle_profile_id?: string;
  spawn_index?: number;
  blueprint_id?: string | null;
  camera?: boolean;
  lidar?: boolean;
  spawn_ego?: boolean;
  control_mode?: "TRAFFIC_MANAGER" | "PROJECT_AI";
  profile?: "LOW" | "STANDARD" | "HIGH";
  map?: string;
}

export interface V31ValidationPayload {
  frames?: number;
  scenario_id?: string;
  vehicle_profile_id?: string;
  spawn_index?: number;
  control_mode?: "TRAFFIC_MANAGER" | "PROJECT_AI";
  profile?: "LOW" | "STANDARD" | "HIGH";
  map?: string;
}