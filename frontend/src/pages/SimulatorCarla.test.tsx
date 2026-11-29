import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { I18nProvider } from "../i18n";
import type { V31SessionStatus, V31Status } from "../types_v3_1";

const runtime = vi.hoisted(() => ({
  status: null as V31Status | null,
  session: null as V31SessionStatus | null,
}));

vi.mock("../lib/api", () => ({
  api: {
    v31Status: vi.fn(),
    v31Connect: vi.fn(),
    v31Runs: vi.fn().mockResolvedValue({ runs: [] }),
    v31Vehicles: vi.fn().mockResolvedValue({ blueprints: [], ego: [], simulation_only: true }),
  },
  errorMessage: (error: unknown) => (error instanceof Error ? error.message : String(error)),
}));

vi.mock("../hooks/useCarlaSession", () => ({
  useCarlaStatus: () => ({ status: runtime.status, loading: false, error: null, refresh: vi.fn() }),
  useCarlaSession: () => ({
    status: runtime.status,
    session: runtime.session,
    sessionId: runtime.session?.session_id ?? null,
    loading: false,
    error: null,
    refresh: vi.fn(),
    selectSession: vi.fn(),
    start: vi.fn(),
    pause: vi.fn(),
    resume: vi.fn(),
    stop: vi.fn(),
    spawnVehicle: vi.fn(),
    destroyVehicle: vi.fn(),
  }),
}));

import { SimulatorCarlaPage } from "./SimulatorCarla";
import { SimulatorCarlaCameraPage } from "./SimulatorCarlaCamera";
import { SimulatorCarlaLidarPage } from "./SimulatorCarlaLidar";
import { SimulatorCarlaSynchronizationPage } from "./SimulatorCarlaSynchronization";
import { SimulatorCarlaValidationPage } from "./SimulatorCarlaValidation";

const blockedStatus = {
  simulator: "carla",
  target_version: "1.0",
  version: "3.1.0",
  api_prefix: "/api/v3_1/carla",
  config: {
    host: "127.0.0.1",
    rpc_port: 2000,
    timeout_s: 10,
    expected_version: "1.0",
    fixed_delta_s: 0.05,
    map: "Town01",
    render_mode: "normal",
    profile: "LOW",
    synchronous: true,
    camera: { width: 640, height: 360, fov: 90 },
    lidar: { channels: 16, range_m: 30, points_per_second: 60000, rotation_frequency: 10, noise_stddev: 0 },
    max_traffic: 0,
    simulation_only: true,
    real_vehicle_control: false,
  },
  hardware_gate: {
    allowed: false,
    source: "report",
    reason: "BLOCKED: host is insufficient and no compatible server is reachable.",
    level: "LEVEL_C_FIXTURE_DEV",
  },
  live_enabled: false,
  server: {
    state: "HARDWARE_BLOCKED",
    package_installed: false,
    server_reachable: false,
    install_path: null,
    owned_process: false,
    hardware_gate: { allowed: false, source: "report", reason: "blocked" },
    message: "No hardware report",
  },
  connection: {
    id: "carla",
    target_version: "1.0",
    support_status: "BLOCKED_BY_HARDWARE",
    host: "127.0.0.1",
    port: 2000,
    connected: false,
    server_version: null,
    client_version: null,
    map: null,
    synchronous_mode: false,
    fixed_delta_s: null,
    no_rendering_mode: false,
    actors: 0,
    sensors: 0,
    owns_world_settings: false,
    reason: null,
    real_vehicle_control: false,
    simulation_only: true,
    port_open: false,
    live_handshake: false,
  },
  sessions: [],
  scenarios: [
    {
      id: "SCN_06_SYNCHRONIZED_FRAMES",
      version: "1.0",
      title: "Synchronized frames",
      requires_live: true,
      sensors: ["camera", "lidar"],
      steps: [],
      assertions: [],
    },
  ],
  perception: {
    status: "NOT_INSTALLED",
    model: null,
    uses_ground_truth: false,
    reason: "No camera model is installed.",
    simulation_only: true,
  },
  simulation_only: true,
  real_vehicle_control: false,
} as unknown as V31Status;

function connection() {
  return blockedStatus.connection;
}

const sessionBase = {
  session_id: "sess-abcdef0123456789",
  state: "RUNNING",
  reason: "running",
  started_at: 1,
  config: blockedStatus.config,
  connection: connection(),
  vehicle: null,
  sensors: [],
  synchronization: {
    session_id: "sess-abcdef0123456789",
    tolerance_s: 0.02,
    buffer_size: 120,
    camera_buffer: 0,
    lidar_buffer: 0,
    last_resolved_frame: 12,
    stats: {
      matched: 12,
      incomplete: 0,
      missing_camera: 0,
      missing_lidar: 0,
      late: 0,
      duplicates: 0,
      out_of_order: 0,
      evicted: 0,
    },
  },
  health: { connected: true, last_frame: 12, stale_sensors: {}, healthy: true },
  frames_recorded: 12,
  collisions: 0,
  lane_invasions: 0,
  last_observation: {
    session_id: "sess-abcdef0123456789",
    simulation_frame: 12,
    simulation_timestamp: 0.6,
    camera_sensor_id: "camera_rgb_front",
    camera_frame: 12,
    camera_timestamp: 0.6,
    lidar_sensor_id: "lidar_top",
    lidar_frame: 12,
    lidar_timestamp: 0.6,
    synchronization_status: "COMPLETE",
    time_delta: 0,
    missing_sensors: [],
    stale_substitution: false,
  },
  simulation_only: true,
  real_vehicle_control: false,
  latest_camera: null,
  latest_lidar: null,
  telemetry_tail: [],
  events_tail: [],
} as unknown as V31SessionStatus;

function renderPage(page: React.ReactElement) {
  return render(
    <I18nProvider>
      <MemoryRouter>{page}</MemoryRouter>
    </I18nProvider>,
  );
}

describe("V3.1 CARLA pages", () => {
  beforeEach(() => {
    window.localStorage.setItem("universal-autopilot-ai.lang", "en");
    runtime.status = blockedStatus;
    runtime.session = null;
  });

  it("reports the blocked gate honestly on the overview", async () => {
    renderPage(<SimulatorCarlaPage />);
    expect((await screen.findAllByText("Live blocked")).length).toBeGreaterThan(0);
    expect(screen.getAllByText("LEVEL_C_FIXTURE_DEV").length).toBeGreaterThan(0);
    expect(
      screen.getByText("BLOCKED: host is insufficient and no compatible server is reachable."),
    ).toBeInTheDocument();
    expect(screen.getByText("No CARLA session has been started.")).toBeInTheDocument();
    expect(screen.getByText("SCN_06_SYNCHRONIZED_FRAMES")).toBeInTheDocument();
  });

  it("never renders a placeholder camera frame", () => {
    runtime.session = sessionBase;
    renderPage(<SimulatorCarlaCameraPage />);
    expect(screen.getByText("No live RGB frame received")).toBeInTheDocument();
    expect(document.querySelector("img")).toBeNull();
  });

  it("labels LiDAR measurements and shows decoded sweep metadata", () => {
    runtime.session = {
      ...sessionBase,
      latest_lidar: {
        sensor_id: "lidar_top",
        kind: "lidar",
        label: "CARLA SIMULATED LIDAR MEASUREMENT",
        frame: 12,
        timestamp: 0.6,
        point_count: 1440,
        rejected_points: 0,
        non_ground_count: 900,
        summary: { frame: 12, points: 1440 },
        data_source: "carla_live",
        simulation_only: true,
      },
    } as unknown as V31SessionStatus;
    renderPage(<SimulatorCarlaLidarPage />);
    expect(screen.getAllByText("CARLA SIMULATED LIDAR MEASUREMENT").length).toBeGreaterThan(0);
    expect(screen.getByText("1,440")).toBeInTheDocument();
  });

  it("shows frame-ID synchronization with stale substitution disabled", () => {
    runtime.session = sessionBase;
    renderPage(<SimulatorCarlaSynchronizationPage />);
    expect(screen.getAllByText("COMPLETE").length).toBeGreaterThan(0);
    expect(screen.getByText("disabled")).toBeInTheDocument();
    expect(screen.getAllByText("Matched by frame ID").length).toBeGreaterThan(0);
  });

  it("marks live validation blocked and lists no fabricated runs", async () => {
    renderPage(<SimulatorCarlaValidationPage />);
    expect(await screen.findByText(/Live validation is blocked on this host/)).toBeInTheDocument();
    expect(screen.getByText("No recorded validation runs.")).toBeInTheDocument();
    expect(screen.getByText("LEVEL_1_SOFTWARE_INTEGRATION")).toBeInTheDocument();
  });
});