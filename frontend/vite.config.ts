import path from 'node:path'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv } from 'vite'

export default defineConfig(({ mode }) => {
  const site = mode === 'site'
  const env = site ? {} : loadEnv(mode, path.resolve(import.meta.dirname, '..'), [
    'SIEVE_CONSOLE_AUTH', 'SIEVE_PASSWORD_AUTH_ENABLED',
  ])
  return {
    cacheDir: process.env.SIEVE_E2E_DEV === '1' ? 'node_modules/.vite-auth-test' : undefined,
    // Share only the two feature flags. Credentials stay in FastAPI.
    define: {
      'import.meta.env.VITE_GOOGLE_MODE': JSON.stringify(env.SIEVE_CONSOLE_AUTH === 'google'),
      'import.meta.env.VITE_PASSWORD_AUTH': JSON.stringify(env.SIEVE_PASSWORD_AUTH_ENABLED === 'true'),
    },
    plugins: [react(), tailwindcss()],
    envDir: site ? false : '..',
    build: site ? { outDir: 'dist-site', rollupOptions: { input: 'site.html' } } : {},
    resolve: {
      alias: {
        '@': path.resolve(import.meta.dirname, './src'),
      },
    },
    server: {
      host: 'localhost',
      port: 5173,
      strictPort: true,
    },
  }
})
