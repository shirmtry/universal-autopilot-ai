import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { I18nProvider, useI18n } from "./i18n";

function Probe() {
  const { lang, setLang, t } = useI18n();
  return (
    <div>
      <span data-testid="lang">{lang}</span>
      <span data-testid="title">{t("dashboard.title")}</span>
      <span data-testid="estimate">{t("benchmarks.estimate", { scenarios: 3, seeds: 10, runs: 30 })}</span>
      <span data-testid="missing">{t("does.not.exist")}</span>
      <button type="button" onClick={() => setLang("vi")}>
        vi
      </button>
    </div>
  );
}

describe("i18n", () => {
  it("defaults to English and interpolates variables", () => {
    render(
      <I18nProvider>
        <Probe />
      </I18nProvider>,
    );
    expect(screen.getByTestId("lang")).toHaveTextContent("en");
    expect(screen.getByTestId("title")).toHaveTextContent("Mission control");
    expect(screen.getByTestId("estimate")).toHaveTextContent("3 scenarios × 10 seeds = 30 runs");
    expect(screen.getByTestId("missing")).toHaveTextContent("does.not.exist");
    expect(document.documentElement.lang).toBe("en");
  });

  it("switches to Vietnamese and persists the choice", async () => {
    const user = userEvent.setup();
    render(
      <I18nProvider>
        <Probe />
      </I18nProvider>,
    );
    await user.click(screen.getByRole("button", { name: "vi" }));
    expect(screen.getByTestId("lang")).toHaveTextContent("vi");
    expect(screen.getByTestId("title")).toHaveTextContent("Trung tâm điều hành");
    expect(window.localStorage.getItem("universal-autopilot-ai.lang")).toBe("vi");
    expect(document.documentElement.lang).toBe("vi");
  });

  it("throws when the hook is used outside the provider", () => {
    const silence = console.error;
    console.error = () => undefined;
    try {
      expect(() => render(<Probe />)).toThrow(/I18nProvider/);
    } finally {
      console.error = silence;
    }
  });
});