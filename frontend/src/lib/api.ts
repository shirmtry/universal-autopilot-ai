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

export function telemetrySocketUrl(): string {
  const base = API_BASE.replace(/\/api\/?$/, "");
  const path = `${base}/ws/telemetry`;
  if (/^https?:/i.test(path)) {
    return path.replace(/^http/i, "ws");
  }
  const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${protocol}//${window.location.host}${path.startsWith("/") ? "" : "/"}${path}`;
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