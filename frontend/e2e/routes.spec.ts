import { expect, test } from "@playwright/test";

const pages = [
  { path: "/dashboard", title: "Mission control" },
  { path: "/simulator", title: "Simulator" },
  { path: "/vehicles", title: "Virtual vehicle profiles" },
  { path: "/ai-lab", title: "AI lab" },
  { path: "/scenarios", title: "Scenario library" },
  { path: "/analytics", title: "Analytics" },
  { path: "/benchmarks", title: "Statistical benchmarks" },
  { path: "/test-reports", title: "Test reports & evidence" },
  { path: "/settings", title: "Settings" },
];

test.describe("dashboard routes", () => {
  for (const { path, title } of pages) {
    test(`${path} renders without runtime errors`, async ({ page }) => {
      const pageErrors: string[] = [];
      page.on("pageerror", (error) => pageErrors.push(error.message));
      await page.goto(path);
      await expect(page.getByRole("heading", { level: 1, name: title })).toBeVisible();
      await expect(page.locator("main.content")).toBeVisible();
      expect(pageErrors).toEqual([]);
    });
  }

  test("navigation sidebar reaches every page", async ({ page }) => {
    await page.goto("/dashboard");
    for (const { path } of pages.slice(1)) {
      await page.locator(`nav.nav a[href="${path}"]`).click();
      await expect.poll(() => new URL(page.url()).pathname).toBe(path);
    }
  });
});