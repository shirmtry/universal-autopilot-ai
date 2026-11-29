/* V3 platform types: sensors, perception, fusion, sessions and capability reports. */

import type { ActorState, EgoState, Json, ScenarioSummary } from "./types";

export interface V3ModelInfo {
  id: string;
  sensor: string;
  status: string;
  trained: boolean;
  validated: boolean;
  method: string;
  uses_ground_truth: boolean;
  note: string;
}

export interface V3CarlaStatus {
  id?: string;
  target_version?: string;
  support_status: string;
  host?: string;
  port?: number;
  connected?: boolean;
  server_version?: string | null;
  client_version?: string | null;
  map?: string | null;
  synchronous_mode?: boolean;
  fixed_delta_s?: number | null;
  no_rendering_mode?: boolean;
  actors?: number;
  sensors?: number;
  owns_world_settings?: boolean;
  reason?: string | null;
  real_vehicle_control: boolean;
  simulation_only?: boolean;
  available?: boolean;
  [key: string]: unknown;
}

export interface V3SumoStatus {
  available: boolean;
  reason?: string;
  [key: string]: unknown;
}

export interface V3Capabilities {
  local_simulator: { available: boolean; sensor_mode: string };
  carla: V3CarlaStatus;
  sumo: V3SumoStatus;
  camera_ingestion: { available: boolean; reason: string };
}

export interface V3Status {
  status: string;
  version: string;
  api_prefix: string;
  source: string;
  sensor_mode: string;
  capabilities: V3Capabilities;
  models: V3ModelInfo[];
  streams: Record<string, number>;
  safety_boundary: string;
  environment: string;
}

export interface V3ScenarioLibrary {
  scenarios: ScenarioSummary[];
  groups: Record<string, string[]>;
  counts: Record<string, number>;
  sensor_mode: string;
  source: string;
  safety_boundary: string;
}

export type V3Point = [number, number, number, number];

export interface V3Cluster {
  cluster_id: string;
  label: string;
  x: number;
  y: number;
  z: number;
  extent: [number, number, number];
  point_count: number;
  confidence: number;
  sensor_id: string;
  frame_id: number;
  source: string;
}

export interface V3Track {
  track_id: string;
  label: string;
  x: number;
  y: number;
  vx: number;
  vy: number;
  speed_mps: number;
  hits: number;
  misses: number;
  age: number;
  confidence: number;
}

export interface V3FusedObject {
  object_id: string;
  label: string;
  x: number | null;
  y: number | null;
  z: number | null;
  length: number | null;
  width: number | null;
  height: number | null;
  status: "fused" | "camera_only" | "lidar_only" | string;
  sensors: string[];
  confidence: number;
  uncertainty_m: number | null;
  provenance: Json;
}

export interface V3Fusion {
  frame_id: number;
  objects: V3FusedObject[];
  status_counts: { fused: number; camera_only: number; lidar_only: number };
  association: {
    matches: number;
    clusters: number;
    detections: number;
    precision: number;
    recall: number;
  };
  sensors_used: string[];
  calibration_id: string;
  source: string;
}

export interface V3Evaluation {
  truth_count: number;
  positioned_objects: number;
  matched: number;
  precision: number;
  recall: number;
  mean_error_m: number | null;
  match_radius_m: number;
  note: string;
}

export interface V3SensorHealth {
  lidar: { available: boolean; healthy: boolean; state: string; last_frame: number | null };
  camera: { available: boolean; healthy: boolean; state: string; reason: string };
}

export interface V3Sync {
  accepted?: boolean;
  frame_id: number;
  state: string;
  pair: Json | null;
  usable?: boolean;
  reason?: string;
  mode?: string;
  note?: string;
}

export interface V3CameraInfo {
  sensor: string;
  model_status: string;
  method: string;
  trained: boolean;
  uses_ground_truth: boolean;
  trained_weights: string;
  note: string;
  available: boolean;
  reason: string;
}

export interface V3SafetyState {
  emergency_active: boolean;
  new_emergency?: boolean;
  latched_reason?: string | null;
  counts?: Record<string, number>;
  events: Array<{ rule: string; severity: string; message: string; t?: number; data?: Json }>;
}

export interface V3SimulationFrame {
  type: string;
  session_id: string;
  run_id: string;
  scenario_id: string;
  scenario_name: string;
  map_id: string;
  seed: number;
  frame_id: number;
  sim_time: number;
  tick: number;
  source: string;
  sensor_mode: string;
  ego: EgoState;
  actors: ActorState[];
  ground_truth: { available: boolean; usage: string };
  lidar: {
    sensor_id: string;
    sensor_type: string;
    source: string;
    point_count: number;
    stream_point_count: number;
    points: number[][];
  };
  camera: V3CameraInfo;
  sensor_health: V3SensorHealth;
  sync: V3Sync;
  clusters: V3Cluster[];
  tracks: V3Track[];
  fusion: V3Fusion;
  evaluation: V3Evaluation;
  planning: Json;
  prediction: {
    method: string;
    max_risk: number;
    unsafe: boolean;
    conflicts: Array<Json>;
  };
  control: Json;
  safety: V3SafetyState;
  models: Json;
  safety_boundary: string;
}

export interface V3SensorFrame {
  type: string;
  session_id: string;
  frame_id: number;
  source: string;
  sensor_mode: string;
  lidar: { point_count: number; stream_point_count: number; points: number[][] };
  camera: V3CameraInfo;
  sync: V3Sync;
  sensor_health: V3SensorHealth;
  clusters: V3Cluster[];
  models: Json;
  safety_boundary: string;
}

export interface V3TelemetryFrame {
  type: string;
  session_id: string;
  frame_id: number;
  sim_time: number;
  tick: number;
  ego: EgoState;
  actors: ActorState[];
  planning: Json;
  prediction: Json;
  control: Json;
  tracks: V3Track[];
  fusion_counts: { fused: number; camera_only: number; lidar_only: number };
  evaluation: V3Evaluation;
  safety: V3SafetyState;
  ai_latency_ms: number | null;
  safety_boundary: string;
}

export interface V3EvidenceSummary {
  path: string;
  files: Array<{ name: string; sha256: string; bytes: number }>;
  manifest_sha256: string;
  verified: boolean | null;
  error: string | null;
}

export interface V3SessionStatus {
  session_id: string;
  run_id: string;
  scenario_id: string;
  scenario_name: string;
  map_id: string;
  profile_id: string;
  model_id: string;
  seed: number;
  real_time: boolean;
  status: string;
  source: string;
  sensor_mode: string;
  started_at: string;
  finished_at: string | null;
  sim_time: number;
  tick: number;
  frame_id: number;
  frames_processed: number;
  done_reason: string | null;
  error: string | null;
  sensor_health: V3SensorHealth | null;
  safety: { emergency_active: boolean; latched_reason: string | null; event_count: number };
  perception: {
    clusters: number;
    tracks: number;
    fusion_counts: { fused: number; camera_only: number; lidar_only: number } | null;
  };
  evidence: V3EvidenceSummary | null;
  summary?: {
    outcome?: string | null;
    success?: boolean | null;
    metrics?: Record<string, number | null>;
    v3_metrics?: Record<string, number | null>;
  };
}

export interface V3EvidenceVerification {
  run_id?: string;
  valid: boolean;
  manifest_present: boolean;
  schema_errors: string[];
  errors: string[];
  files: Array<{
    path: string;
    role?: string;
    ok: boolean;
    expected_sha256?: string;
    actual_sha256?: string | null;
  }>;
}

export interface V3StartPayload {
  scenario_id: string;
  profile_id?: string | null;
  model_id?: string;
  seed?: number | null;
  time_limit?: number | null;
  real_time?: boolean;
  dt?: number | null;
}