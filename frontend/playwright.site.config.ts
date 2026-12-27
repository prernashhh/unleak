import { defineConfig } from '@playwright/test'

const baseURL = 'http://127.0.0.1:8080'
export default defineConfig({
  testDir: './site-e2e',
  use: { baseURL, channel: process.env.PW_CHANNEL || undefined, serviceWorkers: 'block' },
  webServer: {
    command: 'node site.mjs', env: { SITE_HOST: '127.0.0.1' }, url: baseURL, reuseExistingServer: false,
  },
})
