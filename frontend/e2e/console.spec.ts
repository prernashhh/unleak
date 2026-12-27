import { test, expect, type Page } from '@playwright/test'
import type axeCore from 'axe-core'

declare global {
  interface Window { axe: typeof axeCore }
}

const api = 'http://127.0.0.1:18001/api/v1'
const inspect = api + '/playground/inspect'
const policies = api + '/policies'
const sensitive = /reader@example\.org|ghp_Q{36}|example-only|sv_live_|hidden system prompt|E2E_PRIVATE/i
const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true })

const browserErrors = new WeakMap<Page, string[]>()
const oversized = new WeakSet<Page>()
const degraded = new WeakSet<Page>()
test.afterEach(async ({ page }) => {
  expect(browserErrors.get(page)).toEqual([])
})

test.beforeEach(async ({ page, baseURL }) => {
  const errors: string[] = []
  browserErrors.set(page, errors)
  await page.route('**/*', route => {
    const url = new URL(route.request().url())
    if (url.origin === baseURL || url.origin === new URL(api).origin) return route.continue()
    if (url.hostname === 'fonts.googleapis.com') return route.fulfill({ contentType: 'text/css', body: '' })
    errors.push('Unexpected network destination')
    return route.abort()
  })
  page.on('pageerror', () => errors.push('Uncaught exception'))
  page.on('console', message => {
    if (sensitive.test(message.text())) errors.push('Sensitive console message')
    if (message.type() !== 'error') return
    if (oversized.has(page) && message.location().url === inspect && message.text().includes('503')) return
    if (degraded.has(page) && message.text().includes('503')) return
    errors.push('Console error at ' + message.location().lineNumber)
  })
  page.on('response', response => {
    if (response.status() >= 400 && !(oversized.has(page) && response.url() === inspect && response.status() === 503)
      && !(degraded.has(page) && response.status() === 503)) {
      errors.push('Unexpected HTTP ' + response.status())
    }
  })
})

async function audit(page: Page) {
  // Measure settled colors, not a frame of an entrance animation.
  await page.evaluate(() => Promise.all(document.getAnimations()
    .filter(animation => animation.effect?.getTiming().iterations !== Infinity)
    .map(animation => animation.finished.catch(() => {}))))
  await page.addScriptTag({ path: 'node_modules/axe-core/axe.min.js' })
  const issues = await page.evaluate(async () => {
    const results = await window.axe.run(document, {
      runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'] },
    })
    let contrastChecked = results.passes.some(rule => rule.id === 'color-contrast')
    // The modal backdrop can leave axe unable to resolve the guide's background.
    // Measure its rendered text against the opaque dialog and button surfaces.
    const guide = document.querySelector('dialog[open][aria-labelledby="guide-title"]')
    if (guide) {
      function luminance(color: string) {
        const rgb = /^rgb\((\d+), (\d+), (\d+)\)$/.exec(color)
        if (!rgb) throw new Error('Expected an opaque RGB surface')
        const [r, g, b] = rgb.slice(1).map(value => {
          const c = Number(value) / 255
          return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4
        })
        return 0.2126 * r + 0.7152 * g + 0.0722 * b
      }
      const text = [...guide.querySelectorAll('h2, p, li, a, button')]
      contrastChecked = text.length > 0 && text.every(element => {
        const style = getComputedStyle(element)
        const fg = luminance(style.color)
        const bg = luminance(style.backgroundColor === 'rgba(0, 0, 0, 0)'
          ? getComputedStyle(guide).backgroundColor : style.backgroundColor)
        return (Math.max(fg, bg) + 0.05) / (Math.min(fg, bg) + 0.05) >= 4.5
      })
    }
    return {
      contrastChecked,
      violations: results.violations.map(v => [v.id, v.nodes.map(n => n.target)]),
    }
  })
  expect.soft(issues).toEqual({ contrastChecked: true, violations: [] })
}

test('local landing preview keeps Overview available without Google', async ({ page }) => {
  await page.goto('/welcome')
  await expect(page.getByText('Google sign-in unavailable')).toBeVisible()
  await page.getByRole('link', { name: 'Overview' }).click()
  await expect(page).toHaveURL(/\/overview$/)
  await expect(page.locator('nav a[aria-current="page"]')).toHaveText('Overview')
  await expect(page.getByRole('navigation', { name: 'Primary' })).toBeAttached()
})

test('onboarding, keyboard focus, Overview demo and gateway activity', async ({ page }) => {
  await page.goto('/')
  const guide = page.getByRole('dialog')
  await expect(guide).toHaveAccessibleName('Your first inspection')
  await expect(button(page, 'Dismiss guide')).toBeFocused()
  await audit(page)
  await page.keyboard.press('Escape')
  const reopen = button(page, 'Getting started')
  await reopen.focus()
  await page.keyboard.press('Enter')
  await page.keyboard.press('Tab')
  await expect(button(page, 'Explore the demo')).toBeFocused()
  await page.keyboard.press('Escape')
  await expect.soft(reopen).toBeFocused()
  await page.reload()
  await expect(page.getByRole('heading', { name: 'Gateway demo' })).toBeVisible()
  await expect(guide).toHaveCount(0)
  await page.keyboard.press('Tab')
  await expect(page.getByText('Skip to main content')).toBeFocused()
  await page.keyboard.press('Enter')
  await expect(page.getByRole('main')).toBeFocused()
  const total = page.getByText('Gateway requests', { exact: true }).locator('..').locator('dd')
  await expect(total).toHaveText('11')
  await button(page, 'Run demo').click()
  await expect(page.getByText(/REDACTED:EMAIL_ADDRESS/)).toBeVisible()
  await expect(page.locator('.demo-label').last()).toHaveCSS('opacity', '1')
  await button(page, 'Credential').click()
  await button(page, 'Run demo').click()
  await expect(page.getByText('Skipped')).toBeVisible()
  // Measure the displayed decision, not a partially transparent animation frame.
  await expect(page.locator('.demo-label').last()).toHaveCSS('opacity', '1')
  await expect(total).toHaveText('11')
  await page.getByLabel('Recent activity date range').selectOption('1')
  const recent = page.locator('main a[href^="/requests/"]')
  await expect(recent).toHaveCount(5)
  await expect(recent.first()).toContainText('Request 011')
  await audit(page)
  await recent.first().click()
  await expect(page.getByRole('dialog')).toContainText('Local mock')
  await page.keyboard.press('Escape')
  await expect(page).toHaveURL('/#main-content')
})

test('demo explains each outcome and links only a preset to Playground', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' })
  let posts = 0
  page.on('request', r => { if (r.method() === 'POST') posts++ })
  await page.goto('/')
  await button(page, 'Dismiss guide').click()
  for (const [label, preset, decision, finding] of [
    ['Personal data', 'email', 'Redact', 'Email address'],
    ['Clean', 'clean', 'Allow', 'No sensitive data'],
    ['Credential', 'credential', 'Block', 'Password assignment'],
    ['Injection', 'injection', 'Block', 'Attempt to override'],
  ]) {
    await button(page, label).click()
    const prompt = await page.getByText('Sample input', { exact: true }).evaluate(el => el.nextSibling?.textContent)
    expect(prompt).toBeTruthy()
    await button(page, 'Run demo').click()
    const outcome = page.locator('#demo-title').locator('xpath=ancestor::section').getByRole('status')
    await expect(outcome).toContainText(finding)
    await expect(outcome).toContainText(decision + '.')
    const output = decision === 'Block' ? 'Nothing is forwarded.' :
      decision === 'Allow' ? prompt! : prompt!.replace('reader@example.org', '[REDACTED:EMAIL_ADDRESS]')
    await expect(outcome).toContainText(output)
    await page.getByRole('link', { name: 'Test in Playground' }).click()
    await expect(page).toHaveURL('/playground?sample=' + preset)
    await expect(page.getByLabel('Prompt', { exact: true })).toHaveValue(prompt!)
    await page.goBack()
  }
  expect(posts).toBe(0)
  await page.goto('/playground?sample=unknown')
  await expect(page.getByLabel('Prompt', { exact: true })).toHaveValue('')
})

test('Requests pagination, filters, empty state and full-ID navigation', async ({ page }) => {
  await page.goto('/requests?source=gateway')
  await expect(page.locator('tbody tr')).toHaveCount(10)
  await button(page, 'Next page').click()
  await expect(page.locator('tbody tr')).toHaveCount(1)
  const link = page.locator('tbody a').first()
  const path = (await link.getAttribute('href'))!
  expect(path).toMatch(/^\/requests\/[a-f0-9-]{36}\?/)
  const ref = 'Request 001'
  await expect(page.getByText('Local workspace')).toBeVisible()
  await expect(link).toHaveText(ref)
  await page.reload()
  await expect(link).toHaveText(ref)
  await expect(link).toHaveAttribute('href', path)
  await link.focus()
  await page.keyboard.press('Enter')
  await expect(page).toHaveURL(path)
  const dialog = page.getByRole('dialog')
  await expect(dialog).toHaveAccessibleName(ref)
  await expect(button(page, 'Close inspection')).toBeFocused()
  await expect(dialog).not.toContainText(/[a-f0-9]{8}-[a-f0-9]{4}-/)
  await audit(page)
  await page.keyboard.press('Escape')
  await expect(page).toHaveURL(/page=2/)
  await expect(link).toBeFocused()
  // Applying a second filter resets pagination, but never the record's identity.
  await page.getByLabel('Decision').selectOption('allow')
  await expect(page.locator('tbody tr')).toHaveCount(10)
  await button(page, 'Next page').click()
  await expect(page.locator('tbody tr')).toHaveCount(1)
  await expect(link).toHaveText(ref)
  expect((await link.getAttribute('href'))?.split('?')[0]).toBe(path.split('?')[0])
  await page.getByLabel('Decision').selectOption('block')
  await expect(page.getByText('No matching requests')).toBeVisible()
  await button(page, 'Clear filters').click()
  await expect(page.locator('tbody tr')).toHaveCount(10)
})

async function run(page: Page, sample: string, outcome: string) {
  await button(page, sample).click()
  const response = page.waitForResponse(r => r.url() === inspect && r.request().method() === 'POST')
  await button(page, 'Inspect prompt').click()
  const result = await response
  expect(result.status()).toBe(200)
  expect(sensitive.test(await result.text())).toBe(false)
  const body = await result.json()
  expect(body.decision).toBe(outcome.toLowerCase())
  const panel = page.getByRole('region', { name: 'Security checkpoint' })
  await expect(panel.getByText(outcome, { exact: true })).toBeVisible()
  await expect(panel.getByRole('listitem').filter({ hasText: /\d+ ms/ })).toHaveCount(5)
  await expect(panel).not.toContainText(sensitive)
  await expect(panel.getByText('Masked preview')).toHaveCount(outcome === 'Redact' ? 1 : 0)
  return body.request_id as string
}

test('Playground outcomes, privacy, limits, failure and recovery', async ({ page }) => {
  await page.goto('/playground')
  const prompt = page.getByLabel('Prompt', { exact: true })
  await expect(button(page, 'Inspect prompt')).toBeDisabled()
  await prompt.fill('a'.repeat(16385))
  await expect(page.getByRole('alert')).toContainText('Shorten')
  await expect(button(page, 'Inspect prompt')).toBeDisabled()
  await prompt.fill('word '.repeat(2400))
  oversized.add(page)
  const failed = page.waitForResponse(r => r.url() === inspect && r.status() === 503)
  await button(page, 'Inspect prompt').click()
  await failed
  await expect(page.getByRole('alert')).toContainText('Inspection unavailable')
  oversized.delete(page)
  await expect(page.locator('main a')).toHaveCount(0)
  await run(page, 'Clean', 'Allow')
  await run(page, 'Credential', 'Block')
  await run(page, 'Injection', 'Block')
  const id = await run(page, 'PII', 'Redact')
  await expect(page.getByText(/REDACTED:EMAIL_ADDRESS/)).toBeVisible()
  await expect(page.getByText('Default protection')).toBeVisible()
  await audit(page)
  const link = page.locator('main a')
  await expect(link).toHaveAttribute('href', '/requests/' + id)
  await link.click()
  await expect(page.getByRole('dialog')).toContainText('Email address')
  const record = await (await page.request.get(api + '/requests/' + id)).json()
  await expect(page.getByRole('dialog')).toHaveAccessibleName('Request ' + String(record.request_number).padStart(3, '0'))
  await expect(page.getByRole('dialog')).not.toContainText(/REDACTED:/)
  expect(sensitive.test(await (await page.request.get(api + '/requests/' + id)).text())).toBe(false)
  expect(await page.evaluate(() => localStorage.length + sessionStorage.length)).toBe(0)
  expect((await (await page.request.get(api + '/overview')).json()).total_requests).toBe(11)
})


test('policy CRUD changes live PII decisions and restores the baseline', async ({ page, request }) => {
  const original = await (await request.get(policies)).json()
  expect(original).toHaveLength(1)
  const name = 'Synthetic email rule'
  const card = page.getByRole('article').filter({ hasText: name })
  try {
    await page.goto('/policies')
    await expect(page.getByText('Default protection')).toBeVisible()
    await button(page, 'New policy').click()
    const dialog = page.getByRole('dialog')
    const input = dialog.getByLabel('Name', { exact: true })
    await expect(input).toBeFocused()
    await input.fill(name)
    await dialog.getByLabel('Personal data action').selectOption('block')
    await dialog.getByLabel('Injection threshold', { exact: true }).fill('1.1')
    await button(page, 'Save policy').click()
    await expect(dialog).toBeVisible()
    await dialog.getByLabel('Injection threshold', { exact: true }).fill('0.5')
    await audit(page)
    await button(page, 'Save policy').click()
    await expect(card).toBeVisible()
    await page.getByRole('link', { name: 'Playground' }).click()
    await run(page, 'PII', 'Block')
    await expect(page.getByText(name)).toBeVisible()
    await page.locator('main a').click()
    await expect(page.getByRole('dialog')).toContainText(name)
    await button(page, 'Close inspection').click()
    await page.getByRole('link', { name: 'Policies' }).click()
    await card.getByText('Edit').click()
    await dialog.getByLabel('Personal data action').selectOption('redact')
    await button(page, 'Save policy').click()
    await expect(card.getByText('Redact')).toBeVisible()
    await card.getByText('Disable', { exact: true }).click()
    await expect(card.getByText('Disabled')).toBeVisible()
    await card.getByText('Enable', { exact: true }).click()
    await expect(card.getByText('Enabled')).toBeVisible()
    await page.getByRole('link', { name: 'Playground' }).click()
    await run(page, 'PII', 'Redact')
    await page.getByRole('link', { name: 'Policies' }).click()
    await card.getByText('Delete').click()
    await button(page, 'Cancel').click()
    await expect(card.getByRole('button', { name: 'Delete' })).toBeFocused()
    await card.getByText('Delete').click()
    await button(page, 'Delete policy').click()
    await expect(card).toHaveCount(0)
    expect(await (await request.get(policies)).json()).toEqual(original)
  } finally {
    const current = await (await request.get(policies)).json()
    for (const row of current) {
      if (row.config.name === name) await request.delete(policies + '/' + row.id)
    }
    expect(await (await request.get(policies)).json()).toEqual(original)
  }
})

test('loading, invalid response and retry use the live Requests API', async ({ page }) => {
  let resume!: () => void
  const pending = new Promise<void>(resolve => { resume = resolve })
  await page.route(api + '/requests?*', async route => {
    await pending
    await route.fulfill({ json: { error: 'E2E_PRIVATE' } })
  }, { times: 1 })
  await page.goto('/requests', { waitUntil: 'domcontentloaded' })
  try {
    await expect(page.getByText('Loading inspections…')).toBeVisible()
  } finally {
    resume()
  }
  await expect(page.getByRole('alert')).toContainText('Unable to load')
  await expect(page.getByRole('alert')).not.toContainText(sensitive)
  await button(page, 'Try again').click()
  await expect(page.locator('tbody a').first()).toBeVisible()
})

test('Quickstart copy controls, links and navigation', async ({ page, context }) => {
  await context.grantPermissions(['clipboard-read', 'clipboard-write'])
  await page.goto('/quickstart')
  const blocks = page.locator('article pre')
  await expect(blocks).toHaveCount(3)
  for (const [i, label] of ['key creation', 'gateway request', 'key revocation'].entries()) {
    await button(page, 'Copy ' + label).click()
    await expect(page.getByText('Copied')).toHaveCount(i + 1)
    const copied = await page.evaluate(() => navigator.clipboard.readText())
    expect(copied.replaceAll('\r\n', '\n')).toBe(await blocks.nth(i).textContent())
  }
  await audit(page)
  await page.locator('article a[href^="/requests"]').click()
  await expect(page.getByLabel('Source')).toHaveValue('gateway')
  await page.goBack()
  await page.locator('article a[href="/playground"]').click()
  await expect(page.getByLabel('Prompt', { exact: true })).toBeVisible()
})

const routes = [
  ['Overview', '/', '#activity-title'], ['Requests', '/requests', 'tbody a'], ['Policies', '/policies', 'article'],
  ['Playground', '/playground', 'textarea'], ['Quickstart', '/quickstart', 'pre'],
] as const

async function fits(page: Page) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
  expect(await page.locator('body').innerText()).not.toContain('\u2014')
}

for (const colorScheme of ['light', 'dark'] as const) {
  for (const width of [320, 390, 768, 1366, 1920]) {
    test(`${colorScheme} pages at ${width}px: layout, contrast and reduced motion`, async ({ page }) => {
      await page.setViewportSize({ width, height: 900 })
      await page.emulateMedia({ reducedMotion: 'reduce', colorScheme })
      await page.goto('/')
      await button(page, 'Dismiss guide').click()
      await button(page, 'Run demo').click()
      await expect(page.locator('.demo-packet').first()).toHaveCSS('animation-name', 'none')
      for (const [name, , ready] of routes) {
        await page.getByRole('navigation', { name: 'Primary' }).getByRole('link', { name }).click()
        await expect(page.locator(ready).first()).toBeVisible()
        if (name === 'Playground') {
          await run(page, 'PII', 'Redact')
          await expect(page.locator('.checkpoint-step').first()).toHaveCSS('animation-name', 'none')
        }
        await fits(page)
        // Large screens keep narrow margins instead of a fixed column.
        if (width === 1920) expect((await page.getByRole('main').boundingBox())!.width).toBeGreaterThan(1600)
        const links = await page.locator('a[href]').evaluateAll(nodes => nodes.map(a => a.getAttribute('href')))
        for (const link of links) expect(link).toMatch(/^(#main-content|\/(requests(\/[a-f0-9-]{36})?|policies|playground|quickstart|sign-in)?(\?.*)?)$/)
        await audit(page)
      }
    })
  }

  test(`${colorScheme} dialogs and interactive states keep contrast`, async ({ page }) => {
    await page.emulateMedia({ reducedMotion: 'reduce', colorScheme })
    await page.goto('/')
    await audit(page)
    await button(page, 'Dismiss guide').click()
    for (const sample of ['Personal data', 'Clean', 'Credential']) {
      await button(page, sample).click()
      await button(page, 'Run demo').click()
      await audit(page)
    }
    await page.locator('main a[href^="/requests/"]').first().click()
    await expect(page.getByRole('dialog')).toContainText('Stage timings')
    await fits(page)
    await audit(page)
    await page.goto('/policies')
    await button(page, 'New policy').click()
    await audit(page)
    await button(page, 'Cancel').click()
    await page.getByRole('button', { name: 'Delete', exact: true }).click()
    await audit(page)
  })
}

test('theme follows the system until a choice is saved, then persists', async ({ page }) => {
  await page.emulateMedia({ colorScheme: 'dark' })
  await page.goto('/quickstart')
  const body = page.locator('body')
  const dark = 'rgb(19, 20, 22)'
  const light = 'rgb(244, 245, 246)'
  await expect(body).toHaveCSS('background-color', dark)
  await page.emulateMedia({ colorScheme: 'light' })
  await expect(body).toHaveCSS('background-color', light)
  await button(page, 'Switch to dark theme').click()
  await expect(body).toHaveCSS('background-color', dark)
  await page.reload()
  await expect(body).toHaveCSS('background-color', dark)
  await expect.poll(() => page.evaluate(() => localStorage.getItem('sieve.theme'))).toBe('dark')
  await button(page, 'Switch to light theme').click()
  await expect(body).toHaveCSS('background-color', light)
  await page.reload()
  await expect(body).toHaveCSS('background-color', light)
  await expect(button(page, 'Switch to dark theme')).toBeVisible()
})

test('local account link explains Google setup without redirecting home', async ({ page }) => {
  await page.goto('/')
  await button(page, 'Dismiss guide').click()
  await page.getByRole('link', { name: 'Sign in', exact: true }).click()
  await expect(page).toHaveURL(/\/sign-in$/)
  await expect(page.getByText(/This console is in local mode/)).toBeVisible()
  await page.reload()
  await expect(page.getByRole('link', { name: 'Return to local workspace' })).toBeVisible()
})

test('refresh icons finish a turn and the guardian waves on hover', async ({ page }) => {
  await page.goto('/')
  await button(page, 'Dismiss guide').click()
  const glove = page.locator('.guardian .glove')
  await expect(glove).toHaveCSS('animation-name', 'none')
  await page.locator('.guardian').hover()
  await expect(glove).toHaveCSS('animation-name', 'wave')

  for (const [route, name] of [
    ['/', 'Refresh gateway overview and recent activity'],
    ['/requests', 'Refresh requests'],
  ]) {
    await page.goto(route)
    const refresh = button(page, name)
    const icon = refresh.locator('svg')
    for (let click = 0; click < 2; click++) {
      await expect(refresh).toBeEnabled()
      const started = Date.now()
      await refresh.click()
      await expect(icon).toHaveClass(/animate-spin/)
      await expect(icon).not.toHaveClass(/animate-spin/)
      expect(Date.now() - started).toBeGreaterThanOrEqual(950)
    }
  }
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await button(page, 'Refresh requests').click()
  await expect(button(page, 'Refresh requests')).toBeEnabled()
})

test('focus rings use an accent outline with a canvas halo in both themes', async ({ page }) => {
  for (const [colorScheme, ring, halo] of [
    ['light', 'rgb(25, 57, 47)', 'rgb(244, 245, 246)'],
    ['dark', 'rgb(200, 245, 74)', 'rgb(19, 20, 22)'],
  ] as const) {
    await page.emulateMedia({ colorScheme, reducedMotion: 'reduce' })
    await page.goto('/')
    // The guide stays dismissed in local storage for the second theme.
    if (colorScheme === 'light') await button(page, 'Dismiss guide').click()
    for (const target of [button(page, 'Run demo'), page.getByRole('link', { name: 'Open Playground' })]) {
      await target.focus()
      await expect(target).toHaveCSS('outline-width', '3px')
      await expect(target).toHaveCSS('outline-color', ring)
      await expect.poll(() => target.evaluate(el => getComputedStyle(el).boxShadow)).toContain(halo)
    }
  }
})

test('guardian waves again on hover after a Playground result', async ({ page }) => {
  await page.goto('/playground?sample=clean')
  await button(page, 'Inspect prompt').click()
  await expect(page.getByRole('region', { name: 'Security checkpoint' }).getByText('Allow', { exact: true })).toBeVisible()
  await expect.poll(() => page.locator('.guardian .glove').evaluate(el => el.getAnimations().length)).toBe(0)
  await page.mouse.move(5, 5)
  await page.locator('.guardian').hover()
  await expect(page.locator('.guardian .glove')).toHaveCSS('animation-name', 'wave')
})

test('overview refresh stays visible and turns after a failed refresh', async ({ page }) => {
  await page.goto('/')
  await button(page, 'Dismiss guide').click()
  await expect(page.getByRole('heading', { name: 'Gateway demo' })).toBeVisible()
  degraded.add(page)
  await page.route(api + '/**', route => route.fulfill({ status: 503, json: { error: 'unavailable' } }))
  const refresh = button(page, 'Refresh gateway overview and recent activity')
  await refresh.click()
  await expect(page.getByRole('alert')).toContainText('Unable to load this view')
  await expect(refresh).toBeVisible()
  await expect(refresh.locator('svg')).toHaveClass(/animate-spin/)
  await expect(refresh).toBeEnabled()
  await expect(refresh.locator('svg')).not.toHaveClass(/animate-spin/)
  await refresh.click()
  await expect(refresh.locator('svg')).toHaveClass(/animate-spin/)
  await expect(refresh).toBeEnabled()
})
