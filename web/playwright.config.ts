import { defineConfig, devices } from "@playwright/test";

/* Runs against a live server: E2E_BASE_URL=https://... npm run e2e
   E2E_CHANNEL=msedge or chrome uses an installed browser instead of downloading Chromium. */
const channel = process.env.E2E_CHANNEL || undefined;

export default defineConfig({
  testDir: "./e2e",
  timeout: 180_000,
  expect: { timeout: 60_000 },
  workers: 1,
  use: {
    baseURL: process.env.E2E_BASE_URL ?? "http://localhost:8000",
    channel,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [
    { name: "desktop", use: { viewport: { width: 1280, height: 800 } } },
    { name: "mobile", use: { ...devices["Pixel 5"], viewport: { width: 375, height: 740 } } },
  ],
});
