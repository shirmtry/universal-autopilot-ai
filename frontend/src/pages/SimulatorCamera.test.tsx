import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { I18nProvider } from "../i18n";
import type { V3ModelInfo } from "../types_v3";

const { modelsMock, scenariosMock, sessionMock } = vi.hoisted(() => ({
  modelsMock: vi.fn(),
  scenariosMock: vi.fn(),
  sessionMock: {
    status: null,
    frame: null,
    live: false,
    error: null,
    start: vi.fn(),
    control: vi.fn(),
    refresh: vi.fn(),
    clear: vi.fn(),
  },
}));

vi.mock("../lib/api", () => ({
  api: {
    v3Models: modelsMock,
    v3Scenarios: scenariosMock,
  },
  errorMessage: (error: unknown) => String(error),
}));

vi.mock("../hooks/v3Session", () => ({
  useV3Session: () => sessionMock,
}));

import { SimulatorCameraPage } from "./SimulatorCamera";

const cameraModel: V3ModelInfo = {
  id: "camera_detector",
  sensor: "camera",
  status: "NOT_INSTALLED",
  trained: false,
  validated: false,
  method: "none",
  uses_ground_truth: false,
  note: "No camera source connected.",
};

function renderPage() {
  return render(
    <I18nProvider>
      <MemoryRouter>
        <SimulatorCameraPage />
      </MemoryRouter>
    </I18nProvider>,
  );
}

describe("SimulatorCameraPage", () => {
  beforeEach(() => {
    window.localStorage.setItem("universal-autopilot-ai.lang", "en");
    modelsMock.mockResolvedValue({ models: [cameraModel], safety_boundary: "simulation only" });
    scenariosMock.mockResolvedValue({
      scenarios: [],
      groups: {},
      counts: {},
      sensor_mode: "lidar_only",
      source: "local_simulation",
      safety_boundary: "simulation only",
    });
  });

  it("shows an unavailable feed instead of a fabricated camera image", async () => {
    renderPage();
    expect(await screen.findByText("Camera feed unavailable")).toBeInTheDocument();
    expect(screen.getAllByText("NOT_INSTALLED").length).toBeGreaterThan(0);
    expect(screen.getAllByText("No camera source connected.").length).toBeGreaterThan(0);
    expect(document.querySelector("img")).toBeNull();
  });

  it("states the honesty constraints for the camera pipeline", async () => {
    renderPage();
    await screen.findByText("Camera feed unavailable");
    expect(
      screen.getByText(
        "No placeholder or synthetic image is ever labelled as a real CARLA camera frame.",
      ),
    ).toBeInTheDocument();
    expect(
      screen.getByText(
        "Simulator ground truth is never fed into a camera model and reported as a detection.",
      ),
    ).toBeInTheDocument();
    expect(
      screen.getByText(
        "The camera pipeline stays NOT_INSTALLED until a real camera source is connected.",
      ),
    ).toBeInTheDocument();
  });

  it("reports the camera model as untrained and ground-truth free", async () => {
    renderPage();
    await screen.findByText("Camera feed unavailable");
    expect(screen.getAllByText(/^Method:/).length).toBeGreaterThan(0);
    expect(screen.getAllByText("none").length).toBeGreaterThan(0);
    expect(screen.getAllByText("false").length).toBeGreaterThan(0);
  });
});