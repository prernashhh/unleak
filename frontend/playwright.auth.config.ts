import { defineConfig } from '@playwright/test'

const baseURL = 'http://localhost:15174'
const untrusted = process.env.UNLEAK_TEST_UNTRUSTED === '1'

export default defineConfig({
  testDir: './auth-e2e',
  grep: untrusted ? /untrusted API/ : undefined,
  workers: 1,
  use: {
    baseURL, channel: process.env.PW_CHANNEL || undefined, serviceWorkers: 'block',
    trace: 'off', screenshot: 'off', video: 'off',
    launchOptions: { args: ['--host-resolver-rules=MAP localhost:8000 127.0.0.1:9'] },
  },
  webServer: {
    command: process.env.UNLEAK_E2E_DEV === '1'
      ? 'vite --host localhost --port 15174 --strictPort --bypass-lock'
      : 'vite build --outDir dist-e2e && vite preview --outDir dist-e2e --host localhost --port 15174 --strictPort',
    env: { UNLEAK_CONSOLE_AUTH: 'google', UNLEAK_PASSWORD_AUTH_ENABLED: 'true',
      VITE_API_BASE_URL: untrusted ? 'http://127.0.0.1:9' : 'http://localhost:8000' },
    url: baseURL,
  },
})
