import { defineConfig } from '@playwright/test'

export default defineConfig({
  testDir: './e2e',
  fullyParallel: false,
  workers: 1,
  timeout: 90000,
  expect: { timeout: 25000 },
  reporter: 'list',
  use: {
    baseURL: process.env.BAYLINE_WEB_URL ?? 'http://127.0.0.1:5173',
    launchOptions: { executablePath: process.env.PLAYWRIGHT_CHROMIUM_PATH },
    viewport: { width: 1440, height: 900 },
  },
})
