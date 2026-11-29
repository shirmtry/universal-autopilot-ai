import { expect, test } from "@playwright/test";

const backendBase = `http://127.0.0.1:${process.env.PLAYWRIGHT_BACKEND_PORT ?? 8101}/api`;

test("live simulator streams telemetry and stops cleanly", async ({ page, request }) => {
  const start = await request.post(`${backendBase}/simulator/start`, {
    data: { scenario_id: "scn_highway", real_time: true, time_limit: 30 },
  });
  expect(start.ok()).toBeTruthy();
  const session = await start.json();
  const sessionId: string = session.session_id;
  expect(sessionId).toMatch(/^sim_/);

  await page.goto("/simulator");
  await expect(page.getByRole("heading", { level: 1, name: "Simulator" })).toBeVisible();
  await expect(page.locator(".topbar .ws-pill")).toHaveClass(/ws-on/, { timeout: 20_000 });
  await expect(page.locator(".topbar .status-badge")).toContainText("RUNNING", { timeout: 20_000 });

  const stop = await request.post(`${backendBase}/simulator/stop`, { data: { session_id: sessionId } });
  expect(stop.ok()).toBeTruthy();
  await expect(page.locator(".topbar .status-badge")).toContainText("STOPPED", { timeout: 20_000 });
});