import { expect, test } from "@playwright/test";

const backendPort = Number(process.env.PLAYWRIGHT_BACKEND_PORT ?? 8101);
const apiBase = `http://127.0.0.1:${backendPort}/api`;

test.describe("v3 live session", () => {
  test("renders the 3D scene and LiDAR view for a local simulation", async ({ page, request }) => {
    const started = await request.post(`${apiBase}/v3/sessions/start`, {
      data: { scenario_id: "scn_v3_multi_actor_tracking", real_time: true },
    });
    expect(started.ok()).toBeTruthy();
    const { session_id: sessionId } = (await started.json()) as { session_id: string };

    try {
      const pageErrors: string[] = [];
      page.on("pageerror", (error) => pageErrors.push(error.message));

      await page.goto("/simulator/3d");
      await expect(page.getByRole("heading", { level: 1, name: "3D simulator" })).toBeVisible();
      await expect(page.getByText("Not a CARLA render", { exact: true })).toBeVisible();
      await expect(page.getByTestId("scene3d-host").locator("canvas")).toBeVisible();

      await page.locator('nav.nav a[href="/simulator/lidar"]').click();
      await expect(page.getByRole("heading", { level: 1, name: "LiDAR point cloud" })).toBeVisible();
      await expect(page.locator(".lidar-canvas canvas")).toBeVisible();

      await expect
        .poll(async () => {
          const response = await request.get(`${apiBase}/v3/sessions/${sessionId}/frame`);
          if (!response.ok()) return 0;
          const body = (await response.json()) as { frame_id?: number };
          return body.frame_id ?? 0;
        })
        .toBeGreaterThan(0);

      expect(pageErrors).toEqual([]);

      const frameResponse = await request.get(`${apiBase}/v3/sessions/${sessionId}/frame`);
      expect(frameResponse.ok()).toBeTruthy();
      const frame = (await frameResponse.json()) as Record<string, unknown>;
      expect(frame.source).toBe("local_simulation");
      expect(frame.sensor_mode).toBe("lidar_only");
    } finally {
      await request.post(`${apiBase}/v3/sessions/${sessionId}/stop`);
    }
  });
});