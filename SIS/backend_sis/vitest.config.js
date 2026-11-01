import { defineConfig } from 'vitest/config';

export default defineConfig({
  test: {
    environment: 'node',
    // Resets and migrates the *_test database once per run
    globalSetup: ['tests/global-setup.js'],
    setupFiles: ['tests/setup-env.js'],
    // Test files share one real database, so they run one at a time
    fileParallelism: false,
    testTimeout: 20_000,
    hookTimeout: 120_000,
  },
});
