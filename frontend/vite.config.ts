import path from 'node:path'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv } from 'vite'

export default defineConfig(({ mode }) => ({
  cacheDir: process.env.SIEVE_E2E_DEV === '1' ? 'node_modules/.vite-auth-test' : undefined,
  // Share only the mode flag. OAuth credentials stay in FastAPI.
  define: {
    'import.meta.env.VITE_GOOGLE_MODE': JSON.stringify(
      loadEnv(mode, path.resolve(import.meta.dirname, '..'), 'SIEVE_CONSOLE_AUTH').SIEVE_CONSOLE_AUTH === 'google',
    ),
  },
  plugins: [react(), tailwindcss()],
  envDir: '..',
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
}))
