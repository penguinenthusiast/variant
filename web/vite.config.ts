import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// In development Vite serves the app and forwards /api to the Python workbench (Plan 07, D2).
export default defineConfig({
  plugins: [react()],
  server: { port: 5173, proxy: { "/api": "http://127.0.0.1:8000" } },
  build: { outDir: "dist", emptyOutDir: true },
  // Vitest runs the unit tests in src/; the Playwright journeys in e2e/ run with `npx playwright test`.
  test: { environment: "jsdom", setupFiles: ["src/test-setup.ts"], include: ["src/**/*.test.{ts,tsx}"] },
});
