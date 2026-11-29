import { existsSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { defineConfig } from "@playwright/test";

const here = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(here, "..");
const runStamp = new Date().toISOString().replace(/[:.]/g, "-");
const e2eDir = path.join(here, ".e2e");
const frontendPort = Number(process.env.PLAYWRIGHT_FRONTEND_PORT ?? 5174);
const backendPort = Number(process.env.PLAYWRIGHT_BACKEND_PORT ?? 8101);
const venvPython =
  process.platform === "win32"
    ? path.join(repoRoot, "backend", ".venv", "Scripts", "python.exe")
    : path.join(repoRoot, "backend", ".venv", "bin", "python");
const python = process.env.UAA_PYTHON ?? (existsSync(venvPython) ? venvPython : "python");

const frontendUrl = `http://127.0.0.1:${frontendPort}`;
const backendUrl = `http://127.0.0.1:${backendPort}`;

export default defineConfig({
  testDir: path.join(here, "e2e"),
  outputDir: path.join(e2eDir, "test-results", runStamp),
  timeout: 90_000,
  expect: { timeout: 15_000 },
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: [["list"]],
  use: {
    baseURL: frontendUrl,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    channel: process.env.PLAYWRIGHT_CHANNEL ?? "msedge",
  },
  webServer: [
    {
      command: `npm run dev -- --host 127.0.0.1 --port ${frontendPort} --strictPort`,
      cwd: here,
      url: frontendUrl,
      reuseExistingServer: false,
      timeout: 120_000,
      env: {
        ...process.env,
        VITE_API_BASE: `${backendUrl}/api`,
      },
    },
    {
      command: `"${python}" -m uvicorn backend.app.main:app --host 127.0.0.1 --port ${backendPort}`,
      cwd: repoRoot,
      url: `${backendUrl}/api/health`,
      reuseExistingServer: false,
      timeout: 120_000,
      env: {
        ...process.env,
        UAA_ENV: "test",
        UAA_DB_PATH: path.join(e2eDir, `e2e-${runStamp}.db`),
        UAA_REPORTS_DIR: path.join(e2eDir, "reports", runStamp),
        UAA_CORS_ORIGINS: `${frontendUrl},http://localhost:${frontendPort}`,
        UAA_LOG_LEVEL: "WARNING",
        UAA_ENABLE_CARLA_PROBE: "false",
      },
    },
  ],
});