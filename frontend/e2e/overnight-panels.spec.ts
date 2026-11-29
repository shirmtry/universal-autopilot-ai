import { mkdirSync } from "node:fs";
import path from "node:path";

import { expect, test } from "@playwright/test";

const SCREENSHOT_DIR = path.resolve(process.cwd(), "screenshots");

const PANELS = [
  { slug: "carla-dashboard", route: "/simulator/carla" },
  { slug: "carla-vehicles", route: "/simulator/carla/vehicles" },
  { slug: "carla-camera", route: "/simulator/carla/camera" },
  { slug: "carla-lidar", route: "/simulator/carla/lidar" },
  { slug: "carla-synchronization", route: "/simulator/carla/synchronization" },
  { slug: "carla-validation", route: "/simulator/carla/validation" },
  { slug: "test-reports", route: "/test-reports" },
];

test.describe.configure({ mode: "serial" });

test.describe("overnight V3.1 panels", () => {
  for (const panel of PANELS) {
    test(`renders ${panel.slug} and captures a screenshot`, async ({ page }) => {
      const pageErrors: string[] = [];
      page.on("pageerror", (error) => pageErrors.push(error.message));

      await page.goto(panel.route);
      await expect(page.locator("h1.page-title")).toBeVisible();
      await page.waitForTimeout(1000);

      mkdirSync(SCREENSHOT_DIR, { recursive: true });
      await page.screenshot({
        path: path.join(SCREENSHOT_DIR, `${panel.slug}.png`),
        fullPage: true,
      });

      expect(pageErrors).toEqual([]);
    });
  }
});