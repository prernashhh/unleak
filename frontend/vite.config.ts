import { copyFileSync } from 'node:fs'
import path from 'node:path'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv, type Plugin } from 'vite'

// Files for Cloudflare Workers Static Assets. Headers mirror site.mjs, which Docker uses.
const cloudflare: Plugin = {
  name: 'cloudflare-static-assets',
  generateBundle() {
    this.emitFile({ type: 'asset', fileName: '_headers', source: `/*
  Content-Security-Policy: default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'; connect-src 'none'
  X-Content-Type-Options: nosniff
  Referrer-Policy: no-referrer
  Cache-Control: no-cache
` })
    // Keep site.html for Docker, but do not publish it as an extra route.
    this.emitFile({ type: 'asset', fileName: '.assetsignore', source: 'site.html\n' })
  },
  // One HTML file per public route; every other path stays a real 404.
  writeBundle({ dir }) {
    for (const name of ['index', 'welcome', 'demo', 'quickstart']) {
      copyFileSync(path.join(dir!, 'site.html'), path.join(dir!, `${name}.html`))
    }
  },
}

export default defineConfig(({ mode }) => {
  const site = mode === 'site'
  const env = site ? {} : loadEnv(mode, path.resolve(import.meta.dirname, '..'), [
    'UNLEAK_CONSOLE_AUTH', 'UNLEAK_PASSWORD_AUTH_ENABLED',
  ])
  return {
    cacheDir: process.env.UNLEAK_E2E_DEV === '1' ? 'node_modules/.vite-auth-test' : undefined,
    // Share only the two feature flags. Credentials stay in FastAPI.
    define: {
      'import.meta.env.VITE_GOOGLE_MODE': JSON.stringify(env.UNLEAK_CONSOLE_AUTH === 'google'),
      'import.meta.env.VITE_PASSWORD_AUTH': JSON.stringify(env.UNLEAK_PASSWORD_AUTH_ENABLED === 'true'),
    },
    plugins: [react(), tailwindcss(), site && cloudflare],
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
