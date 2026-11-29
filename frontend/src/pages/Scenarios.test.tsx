import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { I18nProvider } from "../i18n";
import type { ScenarioSummary, VehicleProfile } from "../types";

const { scenariosMock, vehiclesMock } = vi.hoisted(() => ({
  scenariosMock: vi.fn(),
  vehiclesMock: vi.fn(),
}));

vi.mock("../lib/api", () => ({
  api: {
    scenarios: scenariosMock,
    vehicles: vehiclesMock,
    scenario: vi.fn(),
    runScenario: vi.fn(),
    runBatch: vi.fn(),
  },
  errorMessage: (error: unknown) => String(error),
}));

import { ScenariosPage } from "./Scenarios";

const scenA: ScenarioSummary = {
  scenario_id: "scn_lane_keeping",
  scenario_name: "Lane keeping",
  description: "Stay centred on a straight two-lane road.",
  difficulty: "easy",
  environment: "clear",
  map_id: "map_straight",
  vehicle_profile: "sedan",
  random_seed: 42,
  time_limit: 60,
  tags: ["lane"],
};

const scenB: ScenarioSummary = {
  scenario_id: "scn_fog",
  scenario_name: "Fog approach",
  description: "Reduced visibility with a lead vehicle.",
  difficulty: "hard",
  environment: "fog",
  map_id: "map_highway",
  vehicle_profile: "sedan",
  random_seed: 7,
  time_limit: 90,
  tags: ["weather", "visibility"],
};

const profile = {
  id: "sedan",
  name: "Sedan",
  category: "car",
  simulated: true,
} as unknown as VehicleProfile;

function renderPage() {
  return render(
    <I18nProvider>
      <MemoryRouter>
        <ScenariosPage />
      </MemoryRouter>
    </I18nProvider>,
  );
}

describe("ScenariosPage", () => {
  beforeEach(() => {
    scenariosMock.mockResolvedValue([scenA, scenB]);
    vehiclesMock.mockResolvedValue([profile]);
  });

  it("renders scenario cards with counts", async () => {
    renderPage();
    expect(await screen.findByRole("heading", { name: "Lane keeping" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Fog approach" })).toBeInTheDocument();
    expect(screen.getByText("2 scenarios")).toBeInTheDocument();
  });

  it("filters by free-text search", async () => {
    const user = userEvent.setup();
    renderPage();
    await screen.findByRole("heading", { name: "Lane keeping" });
    await user.type(screen.getByPlaceholderText(/Search scenarios/), "fog");
    expect(screen.queryByRole("heading", { name: "Lane keeping" })).not.toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Fog approach" })).toBeInTheDocument();
  });

  it("filters by difficulty", async () => {
    const user = userEvent.setup();
    renderPage();
    await screen.findByRole("heading", { name: "Lane keeping" });
    await user.selectOptions(screen.getAllByRole("combobox")[0], "hard");
    expect(screen.queryByRole("heading", { name: "Lane keeping" })).not.toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Fog approach" })).toBeInTheDocument();
  });
});