import { defineConfig } from "@playwright/test";
import os from "node:os";
import path from "node:path";

const appPort = process.env.E2E_APP_PORT ?? "8000";
const templePort = process.env.E2E_TEMPLE_PORT ?? "8765";
const dbPath = path.join(os.tmpdir(), `cla-e2e-${Date.now()}.db`);
const distDir = path.resolve(process.cwd(), "dist");
const xlsx = path.resolve(process.cwd(), "../backend/tests/fixtures/mini_sheet.xlsx");

export default defineConfig({
  testDir: "e2e",
  testMatch: "*.spec.ts",
  timeout: 60_000,
  reporter: "list",
  use: {
    baseURL: `http://127.0.0.1:${appPort}`,
    launchOptions: process.env.PW_CHROMIUM_PATH
      ? { executablePath: process.env.PW_CHROMIUM_PATH }
      : {},
  },
  webServer: [
    {
      command: `${process.env.E2E_PYTHON ?? "python3"} e2e/temple_stub.py ${templePort} ../backend/tests/fixtures/temple_ok.json`,
      url: `http://127.0.0.1:${templePort}/`,
      reuseExistingServer: false,
    },
    {
      command: `uv run uvicorn --factory cla.api.app:create_default_app --port ${appPort}`,
      cwd: "../backend",
      url: `http://127.0.0.1:${appPort}/api/dataset`,
      reuseExistingServer: false,
      timeout: 60_000,
      env: {
        SHEET_XLSX_PATH: xlsx,
        TEMPLE_BASE_URL: `http://127.0.0.1:${templePort}`,
        DATABASE_PATH: dbPath,
        STATIC_DIR: distDir,
        REFERENCE_ENABLED: "false",
      },
    },
  ],
});
