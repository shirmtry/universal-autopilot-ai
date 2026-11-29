import { expect, test } from "@playwright/test";

test("running a scenario from the library shows a result link", async ({ page }) => {
  await page.goto("/scenarios");
  const card = page.locator(".scenario-card").first();
  await expect(card).toBeVisible();

  await card.getByRole("button", { name: "Run headless" }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toBeVisible();
  await dialog.getByRole("button", { name: "Run headless" }).click();

  const evidenceLink = dialog.getByRole("link", { name: "Open run evidence" });
  await expect(evidenceLink).toBeVisible({ timeout: 80_000 });
  await evidenceLink.click();
  await expect(page).toHaveURL(/\/test-reports\?run=run_/);
  await expect(page.getByRole("heading", { level: 1, name: "Test reports & evidence" })).toBeVisible();
});

test("benchmark page requires a scenario selection", async ({ page }) => {
  await page.goto("/benchmarks");
  await expect(page.getByRole("heading", { level: 1, name: "Statistical benchmarks" })).toBeVisible();
  const runButton = page.getByRole("button", { name: "Run benchmark" });
  await expect(runButton).toBeEnabled();
  await page.getByRole("button", { name: "None", exact: true }).click();
  await expect(runButton).toBeDisabled();
  await page.getByRole("button", { name: "All", exact: true }).click();
  await expect(runButton).toBeEnabled();
});