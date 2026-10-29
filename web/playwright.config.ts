import { defineConfig, devices } from "@playwright/test";

// End-to-end journeys (Plan 08, item 6) against a workbench with the scripted model: no spend.
// One-time setup, by you: npx playwright install chromium
export default defineConfig({
  testDir: "e2e",
  timeout: 30_000,
  fullyParallel: false,
  workers: 1,
  use: { baseURL: "http://127.0.0.1:8100", trace: "retain-on-failure" },
  webServer: {
    command: "cd .. && $HOME/.local/bin/uv run --extra workbench python scripts/e2e_server.py 8100",
    url: "http://127.0.0.1:8100/api/meta",
    reuseExistingServer: false,
    timeout: 90_000,
  },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } }, testIgnore: /phone/ },
    { name: "phone", use: { ...devices["Pixel 7"] }, testMatch: /phone/ },
  ],
});
