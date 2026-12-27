import { expect, test } from '@playwright/test'

test('public artifact has no console, API dependency or external assets', async ({ page, baseURL }) => {
  const failures: string[] = []
  page.on('pageerror', () => failures.push('script'))
  page.on('console', message => { if (message.type() === 'error') failures.push('console') })
  await page.route('**/*', route => {
    if (new URL(route.request().url()).origin === baseURL) return route.continue()
    failures.push('external')
    return route.abort()
  })
  const home = await page.goto('/')
  expect(home?.headers()['content-security-policy']).toContain("connect-src 'none'")
  await expect(page.getByText('Google sign-in unavailable')).toBeVisible()
  await page.getByRole('link', { name: 'Explore demo' }).click()
  await page.getByRole('button', { name: 'Run inspection' }).click()
  await expect(page.getByText('Would reach the provider')).toBeVisible()
  await expect(page.getByText(/Registration unavailable/)).toBeVisible()
  await page.goto('/quickstart')
  await expect(page.getByRole('heading', { name: 'Quickstart' })).toBeVisible()
  for (const path of ['/overview', '/sign-in', '/requests', '/api-keys', '/api/v1/session', '/.env']) {
    expect((await page.request.get(path)).status()).toBe(404)
  }
  expect(failures).toEqual([])
})
