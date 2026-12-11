import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";

import { defineConfig, devices } from "@playwright/test";

/**
 * End-to-end against the real backend: FastAPI on a throwaway test database, mail written to files
 * (the tests read verification codes and reset links from there), LLM off, rate limits off.
 *
 *   E2E_DATABASE_URL=postgresql+asyncpg://... npm run e2e:full
 *
 * Never point E2E_DATABASE_URL at a database you care about: the backend migrates it and tests write to it.
 */
const databaseUrl = process.env.E2E_DATABASE_URL;
if (!databaseUrl) throw new Error("E2E_DATABASE_URL is required (a test database)");
const backendDir = resolve(import.meta.dirname, "../../../backend");
const python = process.env.BACKEND_PYTHON ?? ".venv/bin/python";
export const mailDir = process.env.E2E_MAIL_DIR ?? mkdtempSync(join(tmpdir(), "forma-mail-"));
process.env.E2E_MAIL_DIR = mailDir;

const API = "http://localhost:8765";
const WEB = "http://localhost:4174";

export default defineConfig({
  testDir: "e2e-full",
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI
    ? [["github"], ["html", { open: "never", outputFolder: "playwright-report-full" }]]
    : "list",
  use: {
    baseURL: WEB,
    trace: "retain-on-failure",
    ...devices["Desktop Chrome"],
    viewport: { width: 1440, height: 900 },
  },
  webServer: [
    {
      command: `${python} -m alembic -x db_url=${databaseUrl} upgrade head && ${python} seed_admin.py && ${python} -m scripts.import_osm_gyms --from-file tests/fixtures/overpass_sample.json --city İstanbul && ${python} -m uvicorn main:app --port 8765`,
      cwd: backendDir,
      url: `${API}/api/v1/health/ready`,
      reuseExistingServer: false,
      timeout: 120_000,
      env: {
        YOGA_ENV: "test",
        YOGA_DATABASE_URL: databaseUrl,
        YOGA_MAIL_BACKEND: "file",
        YOGA_MAIL_DIR: mailDir,
        YOGA_CORS_ORIGINS: JSON.stringify([WEB]),
        YOGA_APP_BASE_URL: WEB,
        YOGA_RATE_LIMIT_ENABLED: "false",
        // e2e-only admin for reviewing trainer applications (e2e-full/helpers.ts ADMIN)
        YOGA_ADMIN_EMAIL: "e2e-admin@example.com",
        YOGA_ADMIN_PASSWORD: "e2e-admin-password-2026",
        // The agent runs with the scripted fake provider: the graph, safety gates and memory are real.
        YOGA_LLM_ENABLED: "true",
        YOGA_LLM_PROVIDER: "fake",
        YOGA_EMBEDDING_ENABLED: "false",
        YOGA_LOG_JSON: "false",
        YOGA_SHORTS_INTERVAL_SECONDS: "2",
      },
    },
    {
      command:
        "npx vite build --outDir dist-e2e && npx vite preview --outDir dist-e2e --port 4174 --strictPort",
      url: WEB,
      reuseExistingServer: false,
      timeout: 120_000,
      env: { VITE_API_URL: API },
    },
  ],
});
