/* API and telemetry types shared across the dashboard. */

export type Json = Record<string, unknown>;

export interface EgoState {
  x: number;
  y: number;
  heading: number;
  speed_mps: number;
  speed_kmh: number;
  accel_mps2?: number;
  steer_deg?: number;
  [key: string]: unknown;
}

export interface ActorState {
  id: string;
  kind: string;
  x: number;
  y: number;
  heading: number;
  speed_mps: number;
  speed_kmh: number;
  length: number;
  width: number;
  color?: string;
  lane_id?: string | null;
  static?: boolean;
  [key: string]: unknown;
}

export interface SignalState {
  id: string;
  state: string;
  remaining_s: number;
  lanes: string[];
  position: number[];
}

export interface TrackState {
  track_id: string;
  kind: string;
  x: number;
  y: number;
  heading: number;
  speed_mps?: number;
  speed_kmh?: number;
  length?: number;
  width?: number;
  [key: string]: unknown;
}

export interface PredictionConflict {
  track_id: string;
  kind: string;
  min_distance_m: number;
  ttc_s: number | null;
  risk: number;
  confidence: number;
}

export interface TelemetryFrame {
  type: string;
  run_id: string | null;
  session_id: string | null;
  scenario_id: string;
  map_id: string;
  map_name: string;
  bounds: { min_x: number; min_y: number; max_x: number; max_y: number } | number[];
  sim_time: number;
  tick: number;
  seed: number;
  weather: Json;
  ego: EgoState;
  actors: ActorState[];
  signals: SignalState[];
  sensor_health: Record<string, { enabled: boolean; healthy: boolean; failure: string | null }>;
  route_line: number[][];
  perception: {
    mode: string;
    is_ground_truth: boolean;
    accuracy_claim: string;
    available: boolean;
    degraded: boolean;
    track_count: number;
    effective_range_m: number;
    detections: Array<Json>;
    tracks: TrackState[];
    signs: Array<Json>;
  };
  prediction: {
    method: string;
    horizon_s: number;
    conflicts: PredictionConflict[];
    max_risk: number;
    unsafe: boolean;
    ego_future: Array<{ t: number; x: number; y: number }>;
  };
  planning: {
    target_speed_mps: number;
    target_speed_kmh: number;
    target_point: [number, number] | number[];
    reason: string;
    hazards?: Array<Json>;
    [key: string]: unknown;
  };
  control: {
    mode: string;
    throttle: number;
    brake: number;
    steer_deg: number;
    speed_error_mps: number;
    target_speed_kmh: number;
    emergency: boolean;
  };
  safety: {
    emergency_active: boolean;
    new_emergency: boolean;
    latched_reason: string | null;
    counts: Record<string, number>;
    events: Array<{ rule: string; severity: string; message: string; t?: number; data?: Json }>;
  };
  collision: Array<Json>;
  lane_check: Json;
  scripted_events: Array<Json>;
  ai_latency_ms: number;
  environment: {
    signals: Json;
    object_count: number;
    signs: Array<Json>;
    timestamp_s: number;
  };
  [key: string]: unknown;
}

export interface RunSummaryLite {
  outcome?: string;
  success?: boolean;
  done_reason?: string | null;
  metrics?: Record<string, number | null>;
  evidence?: Record<string, unknown>;
}

export interface SessionStatus {
  status: string;
  session_id: string | null;
  run_id?: string | null;
  scenario_id?: string | null;
  scenario_name?: string | null;
  map_id?: string | null;
  profile_id?: string | null;
  seed?: number | null;
  real_time?: boolean | null;
  started_at?: string | null;
  sim_time?: number | null;
  tick?: number | null;
  done_reason?: string | null;
  error?: string | null;
  frame?: TelemetryFrame | null;
  summary?: RunSummaryLite | null;
}

export interface VehicleProfile {
  id: string;
  name: string;
  category: string;
  description?: string;
  dimensions: { length: number; width: number; height: number };
  mass_kg: number;
  wheelbase_m: number;
  max_speed_kmh: number;
  steering: { max_angle_deg: number; max_rate_deg_s: number };
  braking: { max_decel_mps2: number; emergency_decel_mps2: number };
  acceleration: { max_accel_mps2: number };
  dynamics: {
    max_lateral_accel_mps2: number;
    drag_coefficient: number;
    rolling_resistance: number;
    steer_gain: number;
  };
  sensors: Record<string, { enabled: boolean; range_m?: number; fov_deg?: number }>;
  simulated: boolean;
  is_builtin?: boolean;
  safety_boundary?: string;
  [key: string]: unknown;
}

export interface ScenarioSummary {
  scenario_id: string;
  scenario_name: string;
  description: string;
  difficulty: string;
  environment: string;
  map_id: string;
  vehicle_profile: string;
  random_seed: number;
  time_limit: number;
  tags?: string[];
  [key: string]: unknown;
}

export interface ScenarioDetail extends ScenarioSummary {
  traffic_configuration: Json;
  weather_configuration: Json;
  initial_conditions: Json;
  expected_safety_properties: Json;
  evaluation_configuration: Json;
  sensor_configuration: Json;
  scripted_events: Array<Json>;
}

export interface RunRecord {
  id: string;
  session_id?: string | null;
  scenario_id: string;
  profile_id: string;
  model_id: string;
  perception_mode: string;
  seed: number;
  status: string;
  started_at: string;
  finished_at?: string | null;
  duration_s: number;
  distance_m: number;
  config: Json;
  summary: {
    outcome?: string;
    success?: boolean;
    metrics?: Record<string, number | null>;
    checks?: Array<{ key?: string; name?: string; pass: boolean; actual?: number; limit?: number; rule?: string }>;
    scenario?: Json;
    done_reason?: string | null;
    telemetry_hash?: string;
    [key: string]: unknown;
  };
  [key: string]: unknown;
}

export interface MetricDefinition {
  name: string;
  label: string;
  formula: string;
  unit: string;
  period: string;
  source: string;
  validity: string;
  value?: number | null;
}

export interface MetricRecord {
  name: string;
  value: number | null;
  unit: string;
  formula: string;
  period: string;
  source: string;
  validity: string;
}

export interface ReportRecord {
  id: string;
  run_id: string;
  created_at: string;
  outcome: string;
  pass_fail: string;
  evidence_path: string;
  files: string[];
}

export interface AIModel {
  id: string;
  name: string;
  version: string;
  kind: string;
  status: string;
  validated: boolean;
  description: string;
  metrics?: Json;
  versions?: Array<{ version: string; status: string; created_at: string }>;
  [key: string]: unknown;
}

export interface SimulatorInfo {
  id: string;
  name: string;
  available: boolean;
  backend: string;
  real_vehicle_control?: boolean;
  reason?: string;
  notes?: string;
  version?: string;
  [key: string]: unknown;
}

export interface SystemStatus {
  backend: { status: string; version: string; environment: string; uptime_s: number; started_at: string };
  database: {
    status: string;
    engine: string;
    path: string;
    size_bytes: number;
    runs: number;
    completed_runs: number;
    scenarios: number;
    vehicle_profiles: number;
    safety_events: number;
    test_reports: number;
    models: number;
    sessions: number;
  };
  active_simulator: string;
  session: { status: string; session_id: string | null };
  simulators: SimulatorInfo[];
  resources: {
    platform: string;
    python: string;
    cpu_count: number;
    memory: { total_mb: number | null; available_mb: number | null };
    gpu: { cuda_available: boolean; device: string | null; note: string };
    disk_free_gb: number | null;
    disk_total_gb: number | null;
  };
  counts: Record<string, number>;
  safety_boundary: string;
  timestamp: string;
}

export interface Health {
  status: string;
  app: string;
  version: string;
  environment: string;
  timestamp: string;
  database: string;
  active_simulator: string;
  simulation_status: string;
  active_session_id: string | null;
  websocket_clients: number;
  safety_boundary: string;
}

export interface AnalyticsOverview {
  totals: {
    runs: number;
    completed: number;
    aborted: number;
    pass: number;
    fail: number;
    scenarios: number;
    vehicle_profiles: number;
    models: number;
    safety_events: number;
    test_reports: number;
  };
  success_rate_pct: number;
  averages: {
    route_completion_pct: number | null;
    inference_latency_ms: number | null;
    average_speed_kmh: number | null;
  };
  safety: {
    collisions: number;
    lane_violations: number;
    red_light_violations: number;
    emergency_stops: number;
    by_rule: Array<{ rule: string; severity: string; count: number }>;
    timeline: Array<{ t: number; rule: string; severity: string; message: string; run_id: string; scenario_id: string }>;
  };
  per_scenario: Array<{
    scenario_id: string;
    scenario_name: string;
    runs: number;
    pass: number;
    fail: number;
    collisions: number;
    lane_violations: number;
    red_light_violations: number;
    emergency_stops: number;
    avg_completion: number;
    avg_latency_ms: number;
    pass_rate_pct: number;
  }>;
  recent_runs: Array<{
    run_id: string;
    scenario_id: string;
    scenario_name: string;
    status: string;
    started_at: string;
    outcome?: string | null;
    success?: boolean | null;
    completion?: number | null;
    collisions?: number | null;
    latency_ms?: number | null;
    seed: number;
    profile_id: string;
    perception_mode: string;
  }>;
  latency_series: Array<{ run_id: string; scenario_id: string; latency_ms: number; completion: number; started_at: string }>;
}

export interface MapGeometry {
  id: string;
  name: string;
  description: string;
  bounds: { min_x: number; min_y: number; max_x: number; max_y: number };
  lanes: Array<{ id: string; points: number[][]; width: number; speed_limit_kmh: number }>;
  intersections: string[];
  traffic_lights: Array<{
    id: string;
    lanes: string[];
    cycle: { green: number; yellow: number; red: number; offset: number };
    stop_line_offset_m: number;
  }>;
  crosswalks: Array<{
    id: string;
    center: number[];
    size: number[];
    heading: number;
    lanes: string[];
  }>;
  signs: Array<{ id: string; type: string; value?: string | number; position: number[] }>;
  default_route: string[];
  active_session_id?: string | null;
}

export interface SettingsEntry {
  value: unknown;
  updated_at: string;
}

export interface SettingsResponse {
  settings: Record<string, SettingsEntry>;
}

export interface StartPayload {
  scenario_id: string;
  profile_id?: string | null;
  model_id?: string;
  seed?: number | null;
  perception_mode?: "ground_truth" | "demo_perception" | null;
  time_limit?: number | null;
  ego_speed_kmh?: number | null;
  weather?: { condition?: string; visibility?: number; friction?: number; ambient_lux?: number } | null;
  real_time?: boolean;
}

export interface BatchRunResult {
  requested: number;
  executed: number;
  results: Array<{
    run_id: string;
    scenario_id: string;
    scenario_name: string;
    seed: number;
    outcome: string;
    success: boolean;
    metrics: Record<string, number | null>;
  }>;
}

export interface RunResultResponse {
  run_id: string;
  outcome?: string;
  success?: boolean;
  done_reason?: string | null;
  metrics?: Record<string, number | null>;
  checks?: Array<{ key?: string; name?: string; pass: boolean; actual?: number; limit?: number; rule?: string }>;
  evidence?: ReportRecord | null;
  [key: string]: unknown;
}

export interface ReproducibilityResult {
  run_id: string;
  seed: number;
  original_hash: string | null;
  repeat_hash: string | null;
  reproducible: boolean;
  repeat_ticks: number;
  repeat_outcome: string;
}