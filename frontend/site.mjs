import { readFileSync, readdirSync } from 'node:fs'
import { createServer } from 'node:http'

// Only known release assets. No path from a request is passed to the filesystem.
const routes = new Map()
function asset(file, type, paths = ['/' + file]) {
  const body = readFileSync(new URL('./dist-site/' + file, import.meta.url))
  for (const path of paths) routes.set(path, { body, type })
}
asset('site.html', 'text/html; charset=utf-8', ['/', '/welcome', '/demo', '/quickstart'])
asset('theme.js', 'text/javascript')
asset('favicon.svg', 'image/svg+xml')
for (const name of readdirSync(new URL('./dist-site/assets/', import.meta.url))) {
  if (/^[\w.-]+\.(js|css)$/.test(name)) asset('assets/' + name, name.endsWith('.css') ? 'text/css' : 'text/javascript')
}

const server = createServer({ requestTimeout: 10000, headersTimeout: 5000 }, (req, res) => {
  res.setHeader('Content-Security-Policy', "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'; connect-src 'none'")
  res.setHeader('X-Content-Type-Options', 'nosniff')
  res.setHeader('Referrer-Policy', 'no-referrer')
  res.setHeader('Cache-Control', 'no-cache')
  const match = routes.get(req.url.split('?')[0])
  if (!['GET', 'HEAD'].includes(req.method)) return res.writeHead(405, { Allow: 'GET, HEAD' }).end()
  if (!match) return res.writeHead(404).end()
  res.writeHead(200, { 'Content-Type': match.type, 'Content-Length': match.body.length })
  res.end(req.method === 'HEAD' ? undefined : match.body)
})
server.maxConnections = 128
server.listen(8080, process.env.SITE_HOST || '127.0.0.1')
