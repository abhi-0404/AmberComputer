// F-02: the demo path in a real browser. Run from frontend/:  npx playwright test
// Playwright starts its OWN backend (port 8001, a throwaway database in your temp folder, no AI key) and the
// test copy of the app (port 5174, which forwards /api to 8001). Your normal data on port 8000 is never touched.
import { defineConfig, devices } from "@playwright/test";
import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const data = mkdtempSync(join(tmpdir(), "amber-e2e-"));
const python = process.platform === "win32" ? "..\\backend\\.venv\\Scripts\\python.exe" : "../backend/.venv/bin/python";

export default defineConfig({
  testDir: "e2e",
  testMatch: "**/*.e2e.ts",
  timeout: 120_000,
  fullyParallel: false,
  workers: 1, // one backend, one database: the tests run one after another
  reporter: [["list"]],
  use: { baseURL: "http://localhost:5174", trace: "retain-on-failure" },
  projects: [{ name: "desktop", use: { ...devices["Desktop Chrome"], viewport: { width: 1366, height: 900 } } }],
  webServer: [
    {
      command: `"${python}" -m uvicorn app.main:app --port 8001`,
      cwd: "../backend",
      url: "http://127.0.0.1:8001/api/health",
      reuseExistingServer: false, // never test against a server that holds real data
      timeout: 60_000,
      env: {
        ...process.env,
        AMBER_DATA_DIR: data,
        DATABASE_URL: `sqlite:///${join(data, "e2e.db").replace(/\\/g, "/")}`,
        DEMO_MODE: "true", LLM_PROVIDER: "demo", STEP_DELAY_SECONDS: "0", SCHEDULER_TICK_SECONDS: "0",
        GEMINI_API_KEY: "", OPENAI_API_KEY: "", ANTHROPIC_API_KEY: "",
      } as Record<string, string>,
    },
    {
      command: "npm run dev:test",
      url: "http://localhost:5174", // Vite listens on "localhost" (may be IPv6), not 127.0.0.1
      reuseExistingServer: false,
      timeout: 60_000,
    },
  ],
});
