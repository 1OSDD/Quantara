import { defineConfig, devices } from '@playwright/test'

/**
 * End-to-end tests run against a running Quantara server (FastAPI serving the built SPA).
 * Credentials come from the environment (E2E_EMAIL, E2E_PASSWORD, E2E_INVESTOR_EMAIL) and are
 * never committed. See docs/DEVELOPMENT.md.
 */
const baseURL = process.env.E2E_BASE_URL ?? 'http://127.0.0.1:8000'
const channel = process.env.E2E_BROWSER_CHANNEL ?? 'chrome'

export default defineConfig({
  testDir: './e2e',
  outputDir: './e2e/.results',
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: [['list']],
  use: { baseURL, trace: 'retain-on-failure', channel },
  projects: [
    { name: 'desktop', use: { ...devices['Desktop Chrome'], channel, viewport: { width: 1440, height: 900 } } },
    { name: 'mobile', use: { ...devices['Pixel 7'], channel } },
  ],
})
