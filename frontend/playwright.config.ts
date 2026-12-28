import { defineConfig } from '@playwright/test'

export default defineConfig({
  testDir: './e2e',
  globalSetup: './e2e/setup.ts',
  workers: 1,
  timeout: 90_000,
  expect: { timeout: 12_000 },
  reporter: 'list',
  use: {
    baseURL: 'http://127.0.0.1:15173',
    channel: process.env.PW_CHANNEL || undefined,
    viewport: { width: 1366, height: 900 },
    serviceWorkers: 'block',
    trace: 'off',
    screenshot: 'off',
    video: 'off',
  },
  webServer: {
    command: 'vite build --outDir dist-e2e && vite preview --outDir dist-e2e --host 127.0.0.1 --port 15173 --strictPort',
    env: { VITE_API_BASE_URL: 'http://127.0.0.1:18001', UNLEAK_CONSOLE_AUTH: 'local' },
    url: 'http://127.0.0.1:15173',
    reuseExistingServer: false,
  },
})
