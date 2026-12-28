import { defineConfig } from '@playwright/test'

// The browser sees the registered localhost origins. Chrome routes them to spare ports,
// so a running development stack is left alone.
export default defineConfig({
  testDir: './fullstack-e2e',
  globalSetup: './fullstack-e2e/setup.ts',
  workers: 1,
  timeout: 90_000,
  expect: { timeout: 15_000 },
  reporter: 'list',
  use: {
    baseURL: 'http://localhost:5173',
    channel: process.env.PW_CHANNEL || undefined,
    serviceWorkers: 'block', trace: 'off', screenshot: 'off', video: 'off',
    launchOptions: { args: [
      '--host-resolver-rules=MAP localhost:5173 127.0.0.1:15175, MAP localhost:8000 127.0.0.1:18000, MAP accounts.google.com 127.0.0.1:9',
    ] },
  },
  webServer: {
    command: 'vite build --outDir dist-e2e && vite preview --outDir dist-e2e --host 127.0.0.1 --port 15175 --strictPort',
    env: {
      UNLEAK_CONSOLE_AUTH: 'google', UNLEAK_PASSWORD_AUTH_ENABLED: 'true',
      VITE_API_BASE_URL: 'http://localhost:8000',
    },
    url: 'http://127.0.0.1:15175',
    reuseExistingServer: false,
  },
})
