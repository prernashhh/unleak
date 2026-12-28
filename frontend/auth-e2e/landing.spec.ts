import { expect, test } from '@playwright/test'

for (const width of [320, 768, 1366, 1920]) {
  test('public landing at ' + width, async ({ page, context }) => {
    const calls: string[] = []
    await context.route('**/*', route => {
      const url = new URL(route.request().url())
      if (url.origin === 'http://localhost:15174') return route.continue()
      if (url.port === '8000') calls.push(url.pathname)
      return route.abort()
    })
    await page.addInitScript(() => {
      Object.defineProperty(navigator, 'clipboard', { value: {
        writeText: async (text: string) => { document.documentElement.dataset.copied = text },
      } })
    })
    await page.setViewportSize({ width, height: 900 })
    await page.emulateMedia({ colorScheme: 'light', reducedMotion: width < 1000 ? 'reduce' : 'no-preference' })
    await page.goto('/')
    await expect(page.getByRole('heading', { level: 1 })).toContainText('Think freely.')
    await expect(page.getByText(/\[REDACTED:EMAIL_ADDRESS\]/)).toBeVisible()
    for (const theme of ['light', 'dark']) {
      if (theme === 'dark') {
        await page.getByRole('button', { name: 'Switch to dark theme' }).click()
        await page.reload()
        await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
      }
      await expect(page.locator('.landing-wire span')).toHaveCSS('animation-name', width < 1000 ? 'none' : 'transit')
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
      await page.addScriptTag({ path: 'node_modules/axe-core/axe.min.js' })
      const issues = await page.evaluate(async () => {
        const axe = (window as Window & { axe: typeof import('axe-core') }).axe
        const results = await axe.run(document, { runOnly: ['wcag2a', 'wcag2aa', 'wcag21aa'] })
        return results.violations.map(issue => [issue.id, issue.nodes.map(node => node.target)])
      })
      expect(issues).toEqual([])
    }
    await expect(page.getByRole('link', { name: 'Explore demo' })).toHaveAttribute('href', '/demo')
    const guardian = page.getByRole('button', { name: 'Guardian tip' })
    await guardian.focus()
    await page.keyboard.press('Enter')
    await expect(page.getByText(/Try Password/)).toBeVisible()
    for (const name of ['Password', 'Injection']) {
      await page.getByRole('button', { name, exact: true }).click()
      await expect(page.getByText('Nothing forwarded')).toBeVisible()
      await expect(page.getByText('Block', { exact: true })).toBeVisible()
      await page.getByRole('button', { name: 'Replay' }).click()
      await expect(page.getByText('Nothing forwarded')).toBeVisible()
    }
    await page.getByRole('button', { name: 'Safe text' }).click()
    await expect(page.getByText('Summarize the release notes', { exact: true })).toHaveCount(2)
    for (const shell of ['Bash', 'PowerShell']) {
      await page.getByRole('button', { name: shell }).click()
      await page.getByRole('button', { name: 'Copy mock request' }).click()
      await expect(page.getByText('Copied', { exact: true })).toBeVisible()
      const copied = await page.locator('html').getAttribute('data-copied')
      expect(copied).toContain(shell === 'Bash' ? '$UNLEAK_GATEWAY_KEY' : '$env:UNLEAK_GATEWAY_KEY')
      expect(copied).toContain('/v1/chat/completions')
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
    }
    await expect(page.getByRole('button', { name: 'Sign in with Google' })).toBeVisible()
    await page.getByRole('link', { name: 'Open Quickstart' }).click()
    await expect(page.getByRole('heading', { name: 'Quickstart' })).toBeVisible()
    await expect(page.getByText(/Sign in as a workspace owner/)).toBeVisible()
    await expect(page.getByText(/app.workspaces.cli/)).toHaveCount(0)
    expect(calls).toEqual([])
  })
}
