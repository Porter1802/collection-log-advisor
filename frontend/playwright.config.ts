import { defineConfig } from "@playwright/test";
import os from "node:os";
import path from "node:path";

const dbPath = path.join(os.tmpdir(), `cla-e2e-${Date.now()}.db`);
const distDir = path.resolve(process.cwd(), "dist");
const xlsx = path.resolve(process.cwd(), "../backend/tests/fixtures/mini_sheet.xlsx");

export default defineConfig({
  testDir: "e2e",
  testMatch: "*.spec.ts",
  timeout: 60_000,
  reporter: "list",
  use: {
    baseURL: "http://127.0.0.1:8000",
    launchOptions: process.env.PW_CHROMIUM_PATH
      ? { executablePath: process.env.PW_CHROMIUM_PATH }
      : {},
  },
  webServer: [
    {
      command: "python3 e2e/temple_stub.py 8765 ../backend/tests/fixtures/temple_ok.json",
      url: "http://127.0.0.1:8765/",
      reuseExistingServer: false,
    },
    {
      command: "uv run uvicorn --factory cla.api.app:create_default_app --port 8000",
      cwd: "../backend",
      url: "http://127.0.0.1:8000/api/dataset",
      reuseExistingServer: false,
      timeout: 60_000,
      env: {
        SHEET_XLSX_PATH: xlsx,
        TEMPLE_BASE_URL: "http://127.0.0.1:8765",
        DATABASE_PATH: dbPath,
        STATIC_DIR: distDir,
      },
    },
  ],
});
