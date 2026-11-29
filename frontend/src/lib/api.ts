import type {
  AIModel,
  AnalyticsOverview,
  BatchRunResult,
  BenchmarkResult,
  BenchmarkSummary,
  EvidenceVerification,
  Health,
  MapGeometry,
  MetricDefinition,
  MetricRecord,
  ReportRecord,
  ReproducibilityResult,
  RunRecord,
  RunResultResponse,
  ScenarioDetail,
  ScenarioSummary,
  SessionStatus,
  SettingsResponse,
  SimulatorInfo,
  StartPayload,
  SystemStatus,
  VehicleProfile,
} from "../types";
import type {
  V3EvidenceVerification,
  V3Fusion,
  V3ModelInfo,
  V3ScenarioLibrary,
  V3SensorFrame,
  V3SessionStatus,
  V3SimulationFrame,
  V3StartPayload,
  V3Status,
  V3TelemetryFrame,
} from "../types_v3";
import type {
  V31CameraFrame,
  V31EvidencePack,
  V31LidarFrame,
  V31Maps,
  V31RunRecord,
  V31Scenario,
  V31Sensors,
  V31SessionStatus,
  V31StartPayload,
  V31Status,
  V31Synchronization,
  V31ValidationPayload,
  V31ValidationReport,
  V31ValidationRunResult,
  V31Vehicles,
  V31Versions,
} from "../types_v3_1";

export const API_BASE = (import.meta.env.VITE_API_BASE as string | undefined) ?? "/api";

export class ApiError extends Error {
  status: number;
  code: string;
  details: unknown;

  constructor(status: number, code: string, message: string, details: unknown = null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

const DEFAULT_TIMEOUT_MS = 20000;
export const LONG_TIMEOUT_MS = 180000;

async function request<T>(path: string, init?: RequestInit, timeoutMs = DEFAULT_TIMEOUT_MS): Promise<T> {
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), timeoutMs);
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      headers: init?.body ? { "Content-Type": "application/json", ...(init?.headers ?? {}) } : init?.headers,
      ...init,
      signal: controller.signal,
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") {
      throw new ApiError(0, "timeout", `Request timed out after ${Math.round(timeoutMs / 1000)}s.`);
    }
    throw error;
  } finally {
    window.clearTimeout(timer);
  }
  const text = await response.text();
  let payload: unknown = null;
  if (text) {
    try {
      payload = JSON.parse(text);
    } catch {
      payload = { detail: text };
    }
  }
  if (!response.ok) {
    const envelope = payload as { error?: { code?: string; message?: string; details?: unknown }; detail?: unknown } | null;
    const code = envelope?.error?.code ?? `http_${response.status}`;
    let message = envelope?.error?.message ?? "";
    if (!message) {
      const detail = envelope?.detail;
      if (typeof detail === "string") message = detail;
      else if (Array.isArray(detail)) message = detail.map((item) => JSON.stringify(item)).join("; ");
      else if (detail) message = JSON.stringify(detail);
      else message = `Request failed with status ${response.status}.`;
    }
    throw new ApiError(response.status, code, message, envelope?.error?.details ?? envelope?.detail ?? null);
  }
  return payload as T;
}

function qs(params: Record<string, string | number | null | undefined>): string {
  const search = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== null && value !== undefined && value !== "") search.set(key, String(value));
  });
  const encoded = search.toString();
  return encoded ? `?${encoded}` : "";
}

export function exportUrl(runId: string, format: "json" | "csv", kind: "evidence" | "metrics" | "events"): string {
  return `${API_BASE}/runs/${encodeURIComponent(runId)}/export${qs({ format, kind })}`;
}

export function reportFileUrl(runId: string, filename: string): string {
  return `${API_BASE}/reports/${encodeURIComponent(runId)}/file/${encodeURIComponent(filename)}`;
}

function socketUrl(path: string): string {
  const base = API_BASE.replace(/\/api\/?$/, "");
  const full = `${base}${path}`;
  if (/^https?:/i.test(full)) {
    return full.replace(/^http/i, "ws");
  }
  const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${protocol}//${window.location.host}${full.startsWith("/") ? "" : "/"}${full}`;
}

export function telemetrySocketUrl(): string {
  return socketUrl("/ws/telemetry");
}

export type V3Channel = "simulation" | "sensors" | "telemetry";

export function v3SocketUrl(channel: V3Channel, sessionId: string): string {
  return socketUrl(`/ws/v3/${channel}/${encodeURIComponent(sessionId)}`);
}

export type V31Channel = "session" | "camera" | "lidar" | "telemetry";

export function v31SocketUrl(channel: V31Channel, sessionId: string): string {
  return socketUrl(`/ws/v3_1/carla/${channel}/${encodeURIComponent(sessionId)}`);
}

export const api = {
  health: () => request<Health>("/health"),
  systemStatus: () => request<SystemStatus>("/system/status"),
  simulators: () => request<SimulatorInfo[]>("/simulators"),
  simulatorStatus: () => request<SessionStatus>("/simulator/status"),
  maps: () => request<Array<{ id: string; name: string }>>("/maps"),
  world: (mapId: string) => request<MapGeometry>(`/simulator/world${qs({ map_id: mapId })}`),

  startSimulation: (payload: StartPayload) =>
    request<SessionStatus>("/simulator/start", { method: "POST", body: JSON.stringify(payload) }),
  pauseSimulation: (sessionId: string) =>
    request<SessionStatus>("/simulator/pause", { method: "POST", body: JSON.stringify({ session_id: sessionId }) }),
  resumeSimulation: (sessionId: string) =>
    request<SessionStatus>("/simulator/resume", { method: "POST", body: JSON.stringify({ session_id: sessionId }) }),
  stopSimulation: (sessionId: string) =>
    request<SessionStatus>("/simulator/stop", { method: "POST", body: JSON.stringify({ session_id: sessionId }) }),
  resetSimulation: (sessionId: string) =>
    request<SessionStatus>("/simulator/reset", { method: "POST", body: JSON.stringify({ session_id: sessionId }) }),

  vehicles: () => request<VehicleProfile[]>("/vehicles"),
  vehicle: (id: string) => request<VehicleProfile>(`/vehicles/${encodeURIComponent(id)}`),
  createVehicle: (payload: Record<string, unknown>) =>
    request<VehicleProfile>("/vehicles", { method: "POST", body: JSON.stringify(payload) }),
  updateVehicle: (id: string, payload: Record<string, unknown>) =>
    request<VehicleProfile>(`/vehicles/${encodeURIComponent(id)}`, { method: "PUT", body: JSON.stringify(payload) }),
  deleteVehicle: (id: string) =>
    request<null>(`/vehicles/${encodeURIComponent(id)}`, { method: "DELETE" }),

  scenarios: () => request<ScenarioSummary[]>("/scenarios"),
  scenario: (id: string) => request<ScenarioDetail>(`/scenarios/${encodeURIComponent(id)}`),
  createScenario: (payload: Record<string, unknown>) =>
    request<ScenarioDetail>("/scenarios", { method: "POST", body: JSON.stringify(payload) }),
  runScenario: (id: string, payload: Record<string, unknown> = {}) =>
    request<RunResultResponse>(`/scenarios/${encodeURIComponent(id)}/run`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  runBatch: (payload: Record<string, unknown>) =>
    request<BatchRunResult>("/scenarios/batch-run", { method: "POST", body: JSON.stringify(payload) }),

  runs: (limit = 50, scenarioId?: string) =>
    request<RunRecord[]>(`/runs${qs({ limit, scenario_id: scenarioId })}`),
  run: (id: string) => request<RunRecord>(`/runs/${encodeURIComponent(id)}`),
  runMetrics: (id: string) =>
    request<{
      run_id: string;
      metrics: MetricRecord[];
      metric_definitions: MetricDefinition[];
      checks: Array<{ key?: string; name?: string; pass: boolean; actual?: number; limit?: number; rule?: string }>;
      success?: boolean;
    }>(`/runs/${encodeURIComponent(id)}/metrics`),
  runEvents: (id: string) =>
    request<{
      run_id: string;
      events: Array<{ id?: number; t: number; type?: string; rule?: string; severity: string; message: string; data?: Record<string, unknown> }>;
      safety_events: Array<{ id?: number; t: number; type?: string; rule?: string; severity: string; message: string; data?: Record<string, unknown> }>;
    }>(`/runs/${encodeURIComponent(id)}/events`),
  verifyReproducibility: (id: string) =>
    request<ReproducibilityResult>(`/runs/${encodeURIComponent(id)}/verify-reproducibility`, { method: "POST" }),

  verifyEvidence: (id: string) =>
    request<EvidenceVerification>(`/runs/${encodeURIComponent(id)}/verify-evidence`, undefined, LONG_TIMEOUT_MS),

  benchmarks: (limit = 50) => request<BenchmarkSummary[]>(`/benchmarks${qs({ limit })}`),
  benchmark: (id: string) => request<BenchmarkResult>(`/benchmarks/${encodeURIComponent(id)}`),
  runBenchmark: (payload: Record<string, unknown>) =>
    request<BenchmarkResult>("/benchmarks/run", { method: "POST", body: JSON.stringify(payload) }, LONG_TIMEOUT_MS),
  compareBenchmarks: (payload: { current_id: string; baseline_id: string }) =>
    request<Record<string, unknown>>("/benchmarks/compare", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  reports: (limit = 100) => request<ReportRecord[]>(`/reports${qs({ limit })}`),
  metricDefinitions: () => request<MetricDefinition[]>("/metrics/definitions"),
  models: () => request<AIModel[]>("/models"),
  analytics: (limit = 500) => request<AnalyticsOverview>(`/analytics/overview${qs({ limit })}`),
  settings: () => request<SettingsResponse>("/settings"),
  updateSettings: (payload: Record<string, unknown>) =>
    request<SettingsResponse>("/settings", { method: "PUT", body: JSON.stringify(payload) }),

  // ------------------------------------------------------------------ V3 API
  v3Status: () => request<V3Status>("/v3/status"),
  v3Models: () => request<{ models: V3ModelInfo[]; safety_boundary: string }>("/v3/models"),
  v3Scenarios: () => request<V3ScenarioLibrary>("/v3/scenarios"),
  v3Sessions: () => request<{ sessions: V3SessionStatus[] }>("/v3/sessions"),
  v3Session: (sessionId: string) =>
    request<V3SessionStatus>(`/v3/sessions/${encodeURIComponent(sessionId)}`),
  v3Start: (payload: V3StartPayload) =>
    request<V3SessionStatus>("/v3/sessions/start", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  v3Pause: (sessionId: string) =>
    request<V3SessionStatus>(`/v3/sessions/${encodeURIComponent(sessionId)}/pause`, { method: "POST" }),
  v3Resume: (sessionId: string) =>
    request<V3SessionStatus>(`/v3/sessions/${encodeURIComponent(sessionId)}/resume`, { method: "POST" }),
  v3Stop: (sessionId: string) =>
    request<V3SessionStatus>(`/v3/sessions/${encodeURIComponent(sessionId)}/stop`, { method: "POST" }),
  v3Reset: (sessionId: string) =>
    request<V3SessionStatus>(`/v3/sessions/${encodeURIComponent(sessionId)}/reset`, { method: "POST" }),
  v3Frame: (sessionId: string) =>
    request<V3SimulationFrame>(`/v3/sessions/${encodeURIComponent(sessionId)}/frame`),
  v3Sensors: (sessionId: string) =>
    request<V3SensorFrame>(`/v3/sessions/${encodeURIComponent(sessionId)}/sensors`),
  v3Telemetry: (sessionId: string) =>
    request<V3TelemetryFrame>(`/v3/sessions/${encodeURIComponent(sessionId)}/telemetry`),
  v3Fusion: (sessionId: string) =>
    request<{ session_id: string; frame_id: number; fusion: V3Fusion; safety_boundary: string }>(
      `/v3/sessions/${encodeURIComponent(sessionId)}/fusion`,
    ),
  v3SessionEvidence: (sessionId: string) =>
    request<{
      session_id: string;
      run_id: string;
      path: string;
      files: Array<{ name: string; sha256: string; bytes: number }>;
      manifest_sha256: string;
      verification: V3EvidenceVerification;
      error: string | null;
      safety_boundary: string;
    }>(`/v3/sessions/${encodeURIComponent(sessionId)}/evidence`),
  v3VerifyEvidence: (runId: string) =>
    request<V3EvidenceVerification>(`/v3/evidence/${encodeURIComponent(runId)}`),

  // -------------------------------------------------------------- V3.1 CARLA
  v31Status: () => request<V31Status>("/v3_1/carla/status"),
  v31Version: () => request<V31Versions>("/v3_1/carla/version"),
  v31Maps: () => request<V31Maps>("/v3_1/carla/maps"),
  v31Vehicles: () => request<V31Vehicles>("/v3_1/carla/vehicles"),
  v31Connect: () => request<{ status: V31Status; versions: V31Versions }>("/v3_1/carla/connect", { method: "POST" }),
  v31Disconnect: () => request<{ status: V31Status }>("/v3_1/carla/disconnect", { method: "POST" }),
  v31StartSession: (payload: V31StartPayload) =>
    request<V31SessionStatus>("/v3_1/carla/session/start", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  v31Session: (sessionId: string) =>
    request<V31SessionStatus>(`/v3_1/carla/session/${encodeURIComponent(sessionId)}`),
  v31Pause: (sessionId: string) =>
    request<V31SessionStatus>(`/v3_1/carla/session/${encodeURIComponent(sessionId)}/pause`, { method: "POST" }),
  v31Resume: (sessionId: string) =>
    request<V31SessionStatus>(`/v3_1/carla/session/${encodeURIComponent(sessionId)}/resume`, { method: "POST" }),
  v31Stop: (sessionId: string) =>
    request<V31SessionStatus>(`/v3_1/carla/session/${encodeURIComponent(sessionId)}/stop`, { method: "POST" }),
  v31SpawnVehicle: (payload: V31StartPayload & { session_id: string }) =>
    request<V31SessionStatus>("/v3_1/carla/vehicle/spawn", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  v31DestroyVehicle: (sessionId: string) =>
    request<V31SessionStatus>("/v3_1/carla/vehicle/destroy", {
      method: "POST",
      body: JSON.stringify({ session_id: sessionId }),
    }),
  v31Sensors: (sessionId: string) =>
    request<V31Sensors>(`/v3_1/carla/sensors${qs({ session_id: sessionId })}`),
  v31Sensor: (sessionId: string, sensorId: string) =>
    request<V31Sensors["sensors"][number]>(
      `/v3_1/carla/sensors/${encodeURIComponent(sensorId)}${qs({ session_id: sessionId })}`,
    ),
  v31CameraLatest: (sessionId: string) =>
    request<V31CameraFrame>(`/v3_1/carla/camera/latest${qs({ session_id: sessionId })}`),
  v31LidarLatest: (sessionId: string) =>
    request<V31LidarFrame>(`/v3_1/carla/lidar/latest${qs({ session_id: sessionId })}`),
  v31Synchronization: (sessionId: string) =>
    request<V31Synchronization>(`/v3_1/carla/synchronization/status${qs({ session_id: sessionId })}`),
  v31Scenarios: () => request<{ scenarios: V31Scenario[] }>("/v3_1/carla/scenarios"),
  v31Scenario: (scenarioId: string) =>
    request<V31Scenario>(`/v3_1/carla/scenarios/${encodeURIComponent(scenarioId)}`),
  v31RunValidation: (payload: V31ValidationPayload = {}) =>
    request<V31ValidationRunResult>(
      "/v3_1/carla/validation/run",
      { method: "POST", body: JSON.stringify(payload) },
      LONG_TIMEOUT_MS,
    ),
  v31Validation: (runId: string) =>
    request<V31ValidationReport>(`/v3_1/carla/validation/${encodeURIComponent(runId)}`),
  v31Evidence: (runId: string) =>
    request<V31EvidencePack>(`/v3_1/carla/evidence/${encodeURIComponent(runId)}`),
  v31Runs: () => request<{ runs: V31RunRecord[] }>("/v3_1/carla/runs"),
};

export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    const details = error.details;
    if (Array.isArray(details) && details.length > 0) {
      return `${error.message} ${details.map((item) => (typeof item === "string" ? item : JSON.stringify(item))).join(" · ")}`;
    }
    if (typeof details === "string" && details) return `${error.message} ${details}`;
    return error.message;
  }
  if (error instanceof Error) return error.message;
  return String(error);
}