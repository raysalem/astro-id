import { defineConfig } from '@playwright/test';
export default defineConfig({
  testDir: '.', workers: 1, fullyParallel: false, timeout: 900_000,
  // the human-review page: at most 3 cards for the owner (captureForHuman in the gate specs)
  reporter: [['list'], ['./helpers/human-review-reporter.ts', { maxCards: 3, build: process.env.BUILD_HASH }]],
  outputDir: process.env.ASTRO_GUI_RESULTS || 'test-results',
  expect: { timeout: 10_000 },
  use: { actionTimeout: 20_000, channel: process.env.ASTRO_GUI_CHANNEL || 'chrome', viewport: { width: 1440, height: 900 }, trace: 'retain-on-failure' },
});
