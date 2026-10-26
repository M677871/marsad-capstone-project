import { defineConfig } from '@playwright/test';

// End-to-end tests drive the real UI against a real running SIS API. See e2e/env.js for the
// required environment. PW_CHANNEL=msedge|chrome uses an installed browser instead of
// Playwright's bundled Chromium.
export default defineConfig({
  testDir: 'e2e',
  workers: 1,
  retries: 0,
  timeout: 60_000,
  reporter: 'list',
  use: {
    baseURL: process.env.E2E_BASE_URL ?? 'http://localhost:5173',
    channel: process.env.PW_CHANNEL || undefined,
    trace: 'retain-on-failure',
  },
});
