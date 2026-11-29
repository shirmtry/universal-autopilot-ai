import { expect, test } from "@playwright/test";

const backendBase = `http://127.0.0.1:${process.env.PLAYWRIGHT_BACKEND_PORT ?? 8101}/api`;

test("headless run produces a report and verifies evidence integrity", async ({ page, request }) => {
  const response = await request.post(`${backendBase}/scenarios/scn_highway/run`, { data: {} });
  expect(response.ok()).toBeTruthy();
  const run = await response.json();
  expect(run.run_id).toMatch(/^run_/);

  await page.goto("/test-reports");
  await expect(page.getByRole("heading", { level: 1, name: "Test reports & evidence" })).toBeVisible();
  await expect(page.getByText(run.run_id).first()).toBeVisible();

  const verify = page.getByRole("button", { name: "Verify integrity" });
  await expect(verify).toBeEnabled();
  await verify.click();
  await expect(page.getByText("Evidence valid")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText("manifest.json").first()).toBeVisible();
});

test("reports page stays usable when no run is selected", async ({ page }) => {
  await page.goto("/test-reports?run=missing-run");
  await expect(page.getByRole("heading", { level: 1, name: "Test reports & evidence" })).toBeVisible();
  await expect(page.locator("main.content")).toBeVisible();
});