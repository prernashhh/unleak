import { expect, request as http, test, type Page } from '@playwright/test'

const email = 'member@example.test'
const password = 'synthetic orchard lantern 41'

async function outbox() {
  const api = await http.newContext()
  const messages: { to: string, subject: string, text: string }[] =
    await (await api.get('http://127.0.0.1:18000/__test__/outbox')).json()
  await api.dispose()
  return messages
}

test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('sieve.guide.dismissed', '1'))
  await page.route('https://fonts.googleapis.com/**', route => route.fulfill({ contentType: 'text/css', body: '' }))
})

async function signIn(page: Page, secret = password, address = email) {
  await page.goto('/sign-in')
  await page.getByLabel('Email').fill(address)
  await page.getByLabel('Password', { exact: true }).fill(secret)
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
}

async function createAccount(page: Page, address = email) {
  await page.goto('/sign-in')
  await page.getByRole('link', { name: 'Create an account' }).click()
  await expect(page.getByText('Password recovery is not supported.')).toBeVisible()
  await page.getByLabel('Email').fill(address)
  await page.getByLabel('Password', { exact: true }).fill(password)
  await page.getByLabel('Confirm password', { exact: true }).fill(password)
  await page.getByRole('button', { name: 'Create account' }).click()
  await expect(page.getByRole('heading', { name: 'Check your email' })).toBeVisible()
}

test('register, verify, sign in, use the console and sign out', async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 740 })
  await page.goto('/create-account')
  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Password', { exact: true }).fill(password)
  const confirmation = page.getByLabel('Confirm password', { exact: true })
  await confirmation.fill('different synthetic password')
  await page.getByRole('button', { name: 'Create account' }).click()
  await expect(confirmation).toBeFocused()
  await expect(confirmation).toHaveAccessibleDescription('The passwords do not match.')
  await confirmation.fill(password)
  await expect(page.getByRole('alert')).toHaveCount(0)
  await page.setViewportSize({ width: 1280, height: 800 })
  await createAccount(page)

  await signIn(page)
  await expect(page.getByRole('alert')).toContainText('verify their email')
  await page.goto('/policies')
  await expect(page).toHaveURL(/\/sign-in$/)

  const [message] = await outbox()
  expect(message.to).toBe(email)
  const link = /http:\/\/localhost:5173\/verify-email#token=[A-Za-z0-9_-]{43}/.exec(message.text)![0]
  await page.goto(link)
  await expect(page).toHaveURL('http://localhost:5173/verify-email')
  await page.getByLabel('Password', { exact: true }).fill('not the chosen passphrase')
  await page.getByRole('button', { name: 'Verify email' }).click()
  await expect(page.getByRole('alert')).toContainText('Could not verify')
  await page.getByLabel('Password', { exact: true }).fill(password)
  await page.getByRole('button', { name: 'Verify email' }).click()
  await expect(page.getByRole('heading', { name: 'Email verified' })).toBeVisible()

  await page.goto(link)
  await expect(page.getByLabel('Password', { exact: true })).toHaveValue('')
  await expect(page).toHaveURL('http://localhost:5173/verify-email')
  await page.getByLabel('Password', { exact: true }).fill(password)
  const replay = page.waitForResponse(r => r.url().endsWith('/auth/verify-email') && r.request().method() === 'POST')
  await page.getByRole('button', { name: 'Verify email' }).click()
  expect((await replay).status()).toBe(400)
  await expect(page.getByRole('alert')).toContainText('Could not verify')

  await signIn(page)
  await expect(page).toHaveURL(/\/overview$/)
  await page.getByRole('button', { name: 'Account' }).click()
  await expect(page.getByText(email)).toBeVisible()
  await expect(page.getByText('Personal workspace')).toBeVisible()
  await page.keyboard.press('Escape')
  // A real CSRF-protected write and read through the new member's workspace.
  await page.getByRole('link', { name: 'Policies' }).click()
  // Disabling the only rule is refused with 409, which is only reached after CSRF passes.
  const write = page.waitForResponse(r => r.request().method() === 'PATCH')
  await page.getByRole('button', { name: 'Disable' }).first().click()
  expect((await write).status()).toBe(409)
  await page.reload()
  await page.getByRole('button', { name: 'Account' }).click()
  await page.getByRole('button', { name: 'Sign out' }).click()
  await expect(page.getByRole('heading', { name: 'Sign in to Unleak' })).toBeVisible()
  await page.goto('/overview')
  await expect(page).toHaveURL(/\/sign-in$/)
})

test('repeat sign-up looks the same and creates nothing', async ({ page }) => {
  const before = (await outbox()).length
  await createAccount(page)
  await expect.poll(async () => (await outbox()).length).toBe(before + 1)
  const message = (await outbox()).at(-1)!
  expect(message.subject).toBe('Unleak sign-up attempt')
  expect(message.text).not.toContain('#token=')
})

test('Google callback establishes a session and cannot be replayed after logout', async ({ page }) => {
  await page.goto('/sign-in')
  const start = page.waitForResponse(r => r.url() === 'http://localhost:8000/api/v1/auth/google/start')
  const google = page.waitForRequest(r => r.url().startsWith('https://accounts.google.com/o/oauth2/v2/auth'))
  await page.getByRole('button', { name: 'Sign in with Google' }).click()
  expect((await start).status()).toBe(303)
  const params = new URL((await google).url()).searchParams
  const callback = new URL('http://localhost:8000/api/v1/auth/google/callback')
  callback.searchParams.set('state', params.get('state')!)
  callback.searchParams.set('code', params.get('nonce')!)
  // The Google host is mapped to a closed loopback port. Resume in the same cookie jar.
  const consolePage = await page.context().newPage()
  await consolePage.addInitScript(() => localStorage.setItem('sieve.guide.dismissed', '1'))
  await consolePage.route('https://**', route => route.abort())
  await consolePage.goto(callback.href)
  await consolePage.getByRole('button', { name: 'Account', exact: true }).click()
  await expect(consolePage.getByText('google@example.test')).toBeVisible()
  // Another tab shares a valid member cookie. Demo inspection must not read the session.
  const demo = await page.context().newPage()
  const apiCalls: string[] = []
  await demo.route('**/*', route => {
    const origin = new URL(route.request().url()).origin
    if (origin === 'http://localhost:5173') return route.continue()
    if (origin === 'http://localhost:8000') apiCalls.push(route.request().method())
    return route.abort()
  })
  await demo.goto('/demo')
  await demo.getByRole('button', { name: 'Personal data' }).click()
  await demo.getByRole('button', { name: 'Run inspection' }).click()
  await expect(demo.getByText('Redact', { exact: true })).toBeVisible()
  await expect(demo.locator('body')).not.toContainText('google@example.test')
  expect(apiCalls).toEqual([])
  await demo.close()
  await consolePage.getByRole('button', { name: 'Sign out' }).click()
  await expect(consolePage).toHaveURL(/\/sign-in$/)
  await consolePage.goto(callback.href)
  await expect(consolePage.getByRole('heading', { name: 'Sign in to Unleak' })).toBeVisible()
  await consolePage.goto('/overview')
  await expect(consolePage).toHaveURL(/\/sign-in$/)
})

test('owner issues a one-time key, calls the mock gateway and revokes access', async ({ page }) => {
  const address = 'keys@example.test'
  await createAccount(page, address)
  const message = (await outbox()).find(m => m.to === address)!
  await page.goto(/http:\/\/localhost:5173\/verify-email#token=[A-Za-z0-9_-]{43}/.exec(message.text)![0])
  await page.getByLabel('Password', { exact: true }).fill(password)
  await page.getByRole('button', { name: 'Verify email' }).click()
  await expect(page.getByRole('heading', { name: 'Email verified' })).toBeVisible()
  await signIn(page, password, address)
  await page.getByRole('button', { name: 'Account' }).click()
  await page.getByRole('link', { name: 'API Keys' }).click()
  await expect(page.getByText('No API keys yet')).toBeVisible()
  // Exercise copy without sending test credentials to the system clipboard.
  await page.evaluate(() => {
    let value = ''
    Object.defineProperty(navigator, 'clipboard', { value: {
      writeText: async (text: string) => { value = text }, readText: async () => value,
    } })
  })
  await page.getByRole('button', { name: 'Create API key' }).click()
  await page.getByLabel('Key name').fill('Release service')
  await page.getByLabel(/Expiration/).fill('2099-01-01T12:00')
  await page.getByRole('button', { name: 'Create key' }).click()
  await page.getByRole('button', { name: 'Copy key' }).click()
  const key = await page.evaluate(() => navigator.clipboard.readText())
  expect(key.startsWith('sv_live_')).toBe(true)
  await page.getByRole('button', { name: 'Done' }).click()
  await expect(page.getByText('Active', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'Copy gateway request' }).click()
  const example = await page.evaluate(() => navigator.clipboard.readText())
  expect(example.includes(key)).toBe(false)
  expect(example).toContain('$env:SIEVE_GATEWAY_KEY')
  expect(example).toContain('/v1/chat/completions')
  const gateway = () => page.evaluate(async token => {
    const response = await fetch('http://localhost:8000/v1/chat/completions', {
      method: 'POST', headers: { Authorization: 'Bearer ' + token, 'Content-Type': 'application/json' },
      body: JSON.stringify({ model: 'mock-echo-v1', messages: [
        { role: 'user', content: 'Summarize modular architecture boundaries.' },
      ], stream: false }),
    })
    return { status: response.status, object: (await response.json()).object }
  }, key)
  expect(await gateway()).toEqual({ status: 200, object: 'chat.completion' })
  await page.reload()
  await expect(page.getByText(/Last used/)).toBeVisible()
  expect(await page.evaluate(token => [document.body.innerText, JSON.stringify(localStorage),
    JSON.stringify(sessionStorage)].some(value => value.includes(token)), key)).toBe(false)
  await page.getByRole('button', { name: 'Revoke' }).click()
  await page.getByRole('button', { name: 'Cancel' }).click()
  await page.getByRole('button', { name: 'Revoke' }).click()
  await page.getByRole('button', { name: 'Revoke key' }).click()
  await expect(page.getByText('Revoked', { exact: true })).toBeVisible()
  expect((await gateway()).status).toBe(401)
})

test('sign-in limit and narrow screens', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 720 })
  for (const path of ['/sign-in', '/create-account', '/verify-email']) {
    await page.goto(path)
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
  }
  await page.goto('/sign-in')
  await page.getByLabel('Email').fill('limited@example.test')
  await page.getByLabel('Password', { exact: true }).fill(password)
  const submit = page.getByRole('button', { name: 'Sign in', exact: true })
  for (let attempt = 0; attempt < 11; attempt++) {
    const response = page.waitForResponse(r => r.url().endsWith('/auth/login') && r.request().method() === 'POST')
    await submit.click()
    expect((await response).status()).toBe(attempt < 10 ? 401 : 429)
  }
  await expect(page.getByRole('alert')).toContainText('Too many attempts')
})
