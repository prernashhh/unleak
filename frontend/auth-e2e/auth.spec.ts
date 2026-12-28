import { expect, test } from '@playwright/test'

const api = 'http://localhost:8000'
const origin = 'http://localhost:15174'

test.beforeEach(async ({ page, context }) => {
  await page.addInitScript(() => localStorage.setItem('unleak.guide.dismissed', '1'))
  await context.route('**/*', route => {
    if (new URL(route.request().url()).origin === origin) return route.continue()
    return route.abort()
  })
})

if (process.env.UNLEAK_TEST_UNTRUSTED === '1') {
  test('untrusted API cannot receive a verification link or password', async ({ page }) => {
    const calls: string[] = []
    page.on('request', r => { if (r.url().includes('/api/')) calls.push(r.method()) })
    await page.goto('/verify-email#token=' + 'a'.repeat(43))
    await expect(page).toHaveURL(origin + '/verify-email')
    await expect(page.getByRole('alert')).toContainText('Verification unavailable')
    await expect(page.locator('input')).toHaveCount(0)
    expect(calls).toEqual([])
  })
}

test('protected page, Google form, callback, CSRF, workspace change and logout', async ({ page, context }) => {
  const csrf = 'a'.repeat(64)
  let workspace = 'Alpha'
  let signedIn = false
  let changed = false
  let started = false
  const errors: string[] = []
  page.on('pageerror', () => errors.push('page error'))
  await page.route(api + '/**', async route => {
    const request = route.request()
    const path = new URL(request.url()).pathname
    const headers = await request.allHeaders()
    const method = request.method()
    if (path === '/api/v1/auth/google/start') {
      started = method === 'POST' && headers.origin === origin && request.isNavigationRequest()
      return route.fulfill({ contentType: 'text/html', body:
        '<a href="/api/v1/auth/google/callback?code=fixture&state=synthetic">Approve mock sign-in</a>' })
    }
    if (path === '/api/v1/auth/google/callback') {
      signedIn = true
      await context.addCookies([{ name: 'unleak_local_session', value: 'synthetic', url: api, httpOnly: true, sameSite: 'Lax' }])
      return route.fulfill({ contentType: 'text/html', body: '<script>location.replace("' + origin + '/overview")</script>' })
    }
    if (path === '/health') return route.fulfill({ json: { status: 'ok', service: 'fixture' } })
    if (!signedIn) {
      if (path !== '/api/v1/session') errors.push('data loaded before sign-in')
      return route.fulfill({ status: 401, json: {} })
    }
    if (!headers.cookie?.includes('unleak_local_session=synthetic')) errors.push('missing cookie')
    if (method !== 'GET' && headers['x-unleak-csrf'] !== (workspace === 'Alpha' ? csrf : 'b'.repeat(64))) {
      errors.push('invalid CSRF')
    }
    if (path === '/api/v1/session') {
      if (method === 'DELETE') {
        signedIn = false
        return route.fulfill({ status: 204 })
      }
      return route.fulfill({ json: {
        user_id: 'fixture', workspace_id: workspace, workspace_name: workspace,
        email: 'member@example.test', role: workspace === 'Alpha' ? 'owner' : 'viewer',
        csrf_token: workspace === 'Alpha' ? csrf : 'b'.repeat(64),
        idle_expires_at: new Date(Date.now() + 1800000), absolute_expires_at: new Date(Date.now() + 43200000),
      } })
    }
    if (path.endsWith('/overview')) return route.fulfill({ json: {
      total_requests: 0, redacted_requests: 0, blocked_requests: 0, average_latency_ms: null,
    } })
    if (path.endsWith('/requests')) return route.fulfill({ json: { workspace_name: workspace, items: [], total: 0 } })
    if (path.endsWith('/policies/fixture') && method === 'PATCH') {
      changed = true
      return route.fulfill({ json: {} })
    }
    if (path.endsWith('/policies')) return route.fulfill({ json: [{ id: 'fixture', config: {
      name: workspace + ' rules', is_enabled: !changed, priority: 10, inspect_response: true,
      credential: { enabled: true, action: 'block' }, pii: { enabled: true, action: 'redact' },
      injection: { enabled: true, action: 'block', threshold: 0.5 },
    } }] })
    errors.push('unexpected API route')
    return route.abort()
  })
  await page.goto('/policies')
  await page.getByRole('button', { name: 'Sign in with Google' }).click()
  await page.getByText('Approve mock sign-in').click()
  const account = page.getByRole('button', { name: 'Account', exact: true })
  await expect(account).toHaveText('M')
  await expect(page.getByText('member@example.test')).toHaveCount(0)
  await account.click()
  await expect(page.getByText('member@example.test')).toBeVisible()
  await expect(page.getByText(/password/i)).toHaveCount(0)
  await page.keyboard.press('Escape')
  await expect(account).toBeFocused()
  expect(started).toBe(true)
  await page.getByRole('link', { name: 'Policies' }).click()
  await page.getByRole('button', { name: 'Disable' }).click()
  await expect(page.getByRole('button', { name: 'Enable' })).toBeVisible()
  workspace = 'Beta'
  await page.evaluate(() => window.dispatchEvent(new Event('visibilitychange')))
  await expect(page.getByText('Beta rules')).toBeVisible()
  await expect(page.getByText('Alpha rules')).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'Edit' })).toHaveCount(0)
  await account.click()
  await expect(page.getByRole('link', { name: 'API Keys' })).toHaveCount(0)
  await page.getByRole('button', { name: 'Sign out' }).click()
  await expect(page.getByRole('button', { name: 'Sign in with Google' })).toBeVisible()
  expect(signedIn).toBe(false)
  expect(errors).toEqual([])
  expect(await page.evaluate(() => JSON.stringify([localStorage, sessionStorage]))).not.toContain(csrf)
})

test('API keys adapt to narrow screens, expiry and role restrictions', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 720 })
  await page.emulateMedia({ colorScheme: 'dark', reducedMotion: 'reduce' })
  let role = 'owner'
  let reads = 0
  await page.route(api + '/**', route => {
    const path = new URL(route.request().url()).pathname
    if (path.endsWith('/session')) return route.fulfill({ json: {
      user_id: 'one', workspace_id: 'two', workspace_name: 'Example', role,
      email: 'owner@example.test', csrf_token: 'a'.repeat(64),
      idle_expires_at: new Date(Date.now() + 1800000), absolute_expires_at: new Date(Date.now() + 43200000),
    } })
    if (path.endsWith('/api-keys')) {
      reads++
      return route.fulfill({ json: [{
        id: 'fixture', name: 'x'.repeat(120), key_prefix: 'ul_live_12345678', is_active: true,
        created_at: '2025-01-01T00:00:00Z', expires_at: '2025-01-02T00:00:00Z',
        revoked_at: null, last_used_at: null,
      }] })
    }
    return route.fulfill({ json: { total: 0, items: [], total_requests: 0 } })
  })
  await page.goto('/api-keys')
  await expect(page.getByText('Expired', { exact: true })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Revoke' })).toHaveCount(0)
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
  await page.getByRole('button', { name: 'Create API key' }).click()
  await expect(page.getByLabel('Key name')).toBeFocused()
  expect(await page.getByRole('dialog').evaluate(node => node.scrollWidth <= node.clientWidth)).toBe(true)
  await page.keyboard.press('Escape')
  await expect(page.getByRole('dialog')).toHaveCount(0)
  role = 'editor'
  await page.reload()
  await expect(page).toHaveURL(/\/overview$/)
  expect(reads).toBe(1)
})

test('Overview distinguishes Groq replies, local blocks and upstream failures', async ({ page }) => {
  const items = ['redact', 'block', 'error'].map((decision, i) => ({
    request_id: '00000000-0000-4000-8000-00000000000' + i, request_number: i + 1,
    created_at: new Date().toISOString(), source: 'gateway', provider_type: 'groq',
    decision, incomplete: false, latency_ms: 5, status_code: [200, 403, 429][i],
    stage_timings: i === 1 ? {} : { provider: { status: i ? 'error' : 'ok', duration_ms: 2 } },
    findings: [], reason_codes: [], matched_policy_ids: [],
  }))
  await page.route(api + '/**', route => {
    const path = new URL(route.request().url()).pathname
    if (path.endsWith('/session')) return route.fulfill({ json: {
      user_id: 'one', workspace_id: 'two', workspace_name: 'Example', role: 'owner',
      email: 'owner@example.test', csrf_token: 'a'.repeat(64),
      idle_expires_at: new Date(Date.now() + 1800000), absolute_expires_at: new Date(Date.now() + 43200000),
    } })
    if (path.endsWith('/overview')) return route.fulfill({ json: {
      total_requests: 3, allowed_requests: 0, redacted_requests: 1, blocked_requests: 1,
      completed_requests: 1, incomplete_requests: 2, failed_requests: 1,
      groq_replies: 1, average_latency_ms: 5,
    } })
    return route.fulfill({ json: items.find(row => path.endsWith(row.request_id)) ?? { items, total: 3 } })
  })
  await page.goto('/overview')
  await expect(page.getByText('Groq replies received · 1')).toBeVisible()
  await expect(page.getByText('Completed (allowed or redacted) · 1 · Incomplete · 2')).toBeVisible()
  await expect(page.getByText('Groq replied · HTTP 200')).toBeVisible()
  await expect(page.getByText('Not sent to Groq · HTTP 403')).toBeVisible()
  await expect(page.getByText('Groq call failed · HTTP 429')).toBeVisible()
})

test('failed bootstrap, retry, cancellation and mobile theme', async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 760 })
  let failed = true
  await page.route(api + '/api/v1/session', route => route.fulfill({ status: failed ? 503 : 401, json: {} }))
  await page.goto('/sign-in?error=oauth')
  await expect(page.getByRole('alert')).toContainText('Could not check')
  failed = false
  await page.getByText('Try again', { exact: true }).click()
  await expect(page.getByRole('alert')).toContainText('cancelled')
  await page.getByRole('button', { name: /Switch to .* theme/ }).click()
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
})

test('expired session clears private view', async ({ page }) => {
  await page.route(api + '/api/v1/session', route => route.fulfill({ json: {
    user_id: 'fixture', workspace_id: 'alpha', workspace_name: 'Alpha', role: 'viewer',
    email: 'user@example.test', csrf_token: 'c'.repeat(64),
    idle_expires_at: new Date(Date.now() + 1800000), absolute_expires_at: new Date(Date.now() + 43200000),
  } }))
  await page.route(api + '/api/v1/policies', route => route.fulfill({ status: 401, json: {} }))
  await page.goto('/policies')
  await expect(page.getByRole('alert')).toContainText('session expired')
  await expect(page.getByText('user@example.test')).toHaveCount(0)
})

test('password sign-in errors, success and reduced motion', async ({ page }) => {
  let signedIn = false
  let limited = false
  const password = 'a synthetic passphrase for testing'
  await page.route(api + '/**', async route => {
    const request = route.request()
    const path = new URL(request.url()).pathname
    if (path === '/api/v1/auth/login') {
      if (limited) return route.fulfill({ status: 429, json: {} })
      signedIn = request.method() === 'POST' && request.postDataJSON().password === password
      return route.fulfill({ status: signedIn ? 204 : 401, ...(signedIn ? {} : { json: {} }) })
    }
    if (path.endsWith('/session')) return route.fulfill({ status: signedIn ? 200 : 401, json: {
      user_id: 'test', workspace_id: 'one', workspace_name: 'One', email: 'test@example.test',
      role: 'owner', csrf_token: 'a'.repeat(64), idle_expires_at: new Date(Date.now() + 1800000),
      absolute_expires_at: new Date(Date.now() + 43200000),
    } })
    return route.fulfill({ json: { status: 'ok', total: 0, items: [], total_requests: 0,
      redacted_requests: 0, blocked_requests: 0, average_latency_ms: null } })
  })
  await page.goto('/sign-in?error=password_account')
  await expect(page.getByRole('alert')).toContainText('already uses a password')
  await expect(page.getByText(/reset|forgot/i)).toHaveCount(0)
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await expect(page.locator('.login-packet').first()).toHaveCSS('animation-name', 'none')
  await page.getByLabel('Email').fill('test@example.test')
  await page.getByLabel('Password', { exact: true }).fill('the wrong synthetic passphrase')
  const submit = page.getByRole('button', { name: 'Sign in', exact: true })
  await submit.click()
  await expect(page.getByText('Email or password is incorrect.')).toBeVisible()
  limited = true
  await submit.click()
  await expect(page.getByText(/Too many attempts/)).toBeVisible()
  limited = false
  await page.getByLabel('Password', { exact: true }).fill(password)
  await submit.click()
  await expect(page.getByRole('button', { name: 'Account' })).toBeVisible()
  expect(await page.evaluate(() => JSON.stringify([localStorage, sessionStorage]))).not.toContain(password)
})
