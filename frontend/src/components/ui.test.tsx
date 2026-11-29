import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";
import { I18nProvider } from "../i18n";
import { Badge, ErrorBanner, OutcomeBadge, ProgressBar, SeverityBadge, StatusBadge } from "./ui";

function renderWithI18n(node: ReactNode) {
  return render(<I18nProvider>{node}</I18nProvider>);
}

describe("ui primitives", () => {
  it("renders badge tones", () => {
    render(<Badge tone="green">ok</Badge>);
    expect(screen.getByText("ok")).toHaveClass("badge", "badge-green");
  });

  it("maps outcomes to pass/fail/aborted labels", () => {
    renderWithI18n(
      <>
        <OutcomeBadge success />
        <OutcomeBadge success={false} />
        <OutcomeBadge outcome="aborted" />
        <OutcomeBadge outcome="degraded" />
      </>,
    );
    expect(screen.getByText("Pass")).toHaveClass("badge-green");
    expect(screen.getByText("Fail")).toHaveClass("badge-red");
    expect(screen.getByText("Aborted")).toHaveClass("badge-muted");
    expect(screen.getByText("Degraded")).toHaveClass("badge-muted");
  });

  it("maps status and severity to tones", () => {
    renderWithI18n(
      <>
        <StatusBadge status="running" />
        <StatusBadge status="failed" />
        <SeverityBadge severity="critical" />
        <SeverityBadge severity="warning" />
      </>,
    );
    expect(screen.getByText("RUNNING").closest(".status-badge")).toHaveClass("status-running");
    expect(screen.getByText("FAILED").closest(".status-badge")).toHaveClass("status-failed");
    expect(screen.getByText("critical")).toHaveClass("badge-red");
    expect(screen.getByText("warning")).toHaveClass("badge-amber");
  });

  it("clamps progress width between 0 and 100 percent", () => {
    const { container } = render(
      <>
        <ProgressBar value={150} />
        <ProgressBar value={-10} />
        <ProgressBar value={25} max={50} />
      </>,
    );
    const fills = container.querySelectorAll(".progress-fill");
    expect(fills[0]).toHaveStyle({ width: "100%" });
    expect(fills[1]).toHaveStyle({ width: "0%" });
    expect(fills[2]).toHaveStyle({ width: "50%" });
  });

  it("exposes an alert and invokes retry", async () => {
    const user = userEvent.setup();
    const retry = vi.fn();
    renderWithI18n(<ErrorBanner message="backend offline" onRetry={retry} />);
    expect(screen.getByRole("alert")).toHaveTextContent("backend offline");
    await user.click(screen.getByRole("button", { name: "Retry" }));
    expect(retry).toHaveBeenCalledTimes(1);
  });
});