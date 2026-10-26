import { defineConfig } from '@playwright/test';

// Drives the real Mrsad UI against the real Mrsad API and the real SIS (API + hosted login).
// See e2e/env.js for the environment it expects. PW_CHANNEL=msedge|chrome uses an installed
// browser instead of Playwright's bundled Chromium.
export default defineConfig({
  testDir: 'e2e',
  workers: 1,
  retries: 0,
  timeout: 90_000,
  reporter: 'list',
  use: {
    baseURL: process.env.E2E_BASE_URL ?? 'http://localhost:5174',
    channel: process.env.PW_CHANNEL || undefined,
    trace: 'retain-on-failure',
  },
});
