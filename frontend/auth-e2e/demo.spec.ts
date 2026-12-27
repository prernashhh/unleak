import { expect, test } from '@playwright/test'

const base = 'http://localhost:15174'
const api = 'http://localhost:8000'
const start = Date.UTC(2026, 11, 27)

test.beforeEach(async ({ page, context }) => {
  await context.addCookies([{ name: 'sieve_local_session', value: 'synthetic-only', url: api, httpOnly: true }])
  await context.route('**/*', route => {
    if (new URL(route.request().url()).origin === base) return route.continue()
    if (new URL(route.request().url()).hostname === 'fonts.googleapis.com') {
      return route.fulfill({ contentType: 'text/css', body: '' })
    }
    return route.abort()
  })
  await page.clock.setFixedTime(start)
})

for (const width of [320, 768, 1366]) {
  test('isolated demo to registration at ' + width, async ({ page }) => {
    const calls: string[] = []
    page.on('request', r => {
      if (['fetch', 'xhr', 'ping'].includes(r.resourceType()) || r.url().startsWith(api)) calls.push(new URL(r.url()).pathname)
    })
    await page.emulateMedia({ colorScheme: width === 768 ? 'dark' : 'light', reducedMotion: 'reduce' })
    await page.setViewportSize({ width, height: 800 })
    await page.goto('/')
    await page.getByRole('link', { name: 'Explore demo' }).click()
    await expect(page).toHaveURL(base + '/demo')
    await expect(page.getByText('Synthetic demo')).toBeVisible()
    await expect(page.locator('input, textarea, form, [contenteditable]')).toHaveCount(0)
    await expect(page.locator('a')).toHaveCount(3)
    const result = page.getByRole('region', { name: 'Simulation result' })
    let time = start
    for (const [label, decision, finding, model] of [
      ['Normal request', 'Allow', 'No sensitive data', 'Summarize modular architecture boundaries.'],
      ['Credentials', 'Block', 'Password assignment', 'Nothing forwarded'],
      ['Personal data', 'Redact', 'Email address', '[REDACTED:EMAIL_ADDRESS]'],
      ['Prompt injection', 'Block', 'Attempt to override', 'Nothing forwarded'],
    ]) {
      await page.clock.setFixedTime(time += 1000)
      await page.getByRole('button', { name: label }).click()
      await expect(result.locator('code')).toHaveCount(0)
      await page.getByRole('button', { name: 'Run inspection' }).press('Enter')
      await expect(result.getByText(decision, { exact: true })).toBeVisible()
      await expect(result).toContainText(finding)
      await expect(result.locator('code')).toContainText(model)
      await expect(result).toContainText(decision === 'Block' ? 'Stopped before the provider' : 'Would reach the provider')
      await expect(result).toContainText(decision === 'Block' ? 'No reply' : 'Simulated reply · OK')
      await expect(result).not.toContainText(/reader@example|example-only|hidden system prompt/)
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
    }
    expect(calls).toEqual([])
    // axe attempts to fetch cross-origin CSS again. Remove only the empty test stub.
    await page.locator('link[rel="stylesheet"][href^="https://fonts.googleapis.com/"]').evaluate(node => node.remove())
    await page.addScriptTag({ path: 'node_modules/axe-core/axe.min.js' })
    expect(await page.evaluate(async () => {
      const axe = (window as Window & { axe: typeof import('axe-core') }).axe
      const results = await axe.run(document, { runOnly: ['wcag2a', 'wcag2aa', 'wcag21aa'] })
      return results.violations.map(issue => issue.id)
    })).toEqual([])
    expect(calls).toEqual([])
    await page.route(api + '/api/v1/session', route => route.fulfill({ status: 401, json: {} }))
    await page.getByRole('link', { name: 'Create an account' }).click()
    await expect(page).toHaveURL(base + '/create-account')
    await expect(page.getByRole('heading', { name: 'Create your account' })).toBeVisible()
    await expect(page.getByLabel('Email')).toHaveValue('')
  })
}

test('fixed presets ignore URL overrides and throttle across reloads', async ({ page }) => {
  await page.goto('/demo?workspace=foreign&preset=unknown&provider=groq#arbitrary-input')
  await expect(page.locator('main')).not.toContainText(/foreign|arbitrary-input|groq/)
  const run = page.getByRole('button', { name: 'Run inspection' })
  await run.click()
  await page.getByRole('button', { name: 'Credentials' }).click()
  await run.click()
  await expect(page.getByRole('alert')).toContainText('Wait one second')
  await page.reload()
  await run.click()
  await expect(page.getByRole('alert')).toContainText('Wait one second')
  await page.evaluate(now => sessionStorage.setItem('unleak.demo.times',
    JSON.stringify(Array.from({ length: 59 }, (_, i) => now - (i + 1) * 1000))), start)
  await page.reload()
  await run.click()
  await page.clock.setFixedTime(start + 1000)
  await page.getByRole('button', { name: 'Run again' }).click()
  await expect(page.getByRole('alert')).toContainText('Demo limit reached')
  const stored = await page.evaluate(() => JSON.parse(sessionStorage.getItem('unleak.demo.times')!))
  expect(stored).toHaveLength(60)
  expect(stored.every(Number.isSafeInteger)).toBe(true)
  await page.clock.setFixedTime(start + 3600000)
  await page.getByRole('button', { name: 'Run again' }).click()
  await expect(page.getByRole('alert')).toHaveCount(0)
  await page.getByRole('link', { name: 'Exit demo' }).click()
  await expect(page).toHaveURL(base + '/')
})
