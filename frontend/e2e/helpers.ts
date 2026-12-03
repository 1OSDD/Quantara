import { AxeBuilder } from '@axe-core/playwright'
import { expect, type Page } from '@playwright/test'

export const ADMIN = { email: process.env.E2E_EMAIL ?? '', password: process.env.E2E_PASSWORD ?? '' }
export const INVESTOR = { email: process.env.E2E_INVESTOR_EMAIL ?? '', password: process.env.E2E_PASSWORD ?? '' }
export const SHOTS = process.env.E2E_SCREENSHOT_DIR

export async function signIn(page: Page, who = ADMIN) {
  if (!who.email || !who.password) throw new Error('Set E2E_EMAIL / E2E_PASSWORD (see docs/DEVELOPMENT.md)')
  await page.goto('/login')
  await page.getByLabel('Email').fill(who.email)
  await page.getByLabel('Password', { exact: true }).fill(who.password)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page).not.toHaveURL(/\/login/)
}

/** Sets the theme in this browser and, when signed in, in the account (which the app follows). */
export async function setTheme(page: Page, theme: 'light' | 'dark' | 'system', reload = true) {
  await saveAccountTheme(page, theme)
  await page.evaluate((t) => localStorage.setItem('quantara.theme', t), theme)
  if (!reload) return
  await page.reload()
  if (theme !== 'system') await expect(page.locator('html')).toHaveAttribute('data-theme', theme)
}

export async function saveAccountTheme(page: Page, theme: 'light' | 'dark' | 'system') {
  await page.evaluate(async (t) => {
    const me = await fetch('/api/v1/auth/me')
    if (!me.ok) return
    const { csrf_token: csrf } = (await me.json()) as { csrf_token: string }
    const s = (await (await fetch('/api/v1/account/settings')).json()) as { preferences: Record<string, unknown> }
    await fetch('/api/v1/account/preferences', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrf },
      body: JSON.stringify({ ...s.preferences, theme: t }),
    })
  }, theme)
}

/** WCAG 2.2 AA scan; any violation fails the test with a readable summary. */
export async function expectNoA11yViolations(page: Page) {
  // Entrance animations fade content in; scanning mid-fade measures blended colours.
  await page.evaluate(() =>
    Promise.all(document.getAnimations().filter((a) => a.effect?.getTiming().iterations !== Infinity).map((a) => a.finished.catch(() => undefined))),
  )
  const results = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'])
    .analyze()
  const summary = results.violations.map(
    (v) => `${v.id} (${v.impact}): ${v.nodes.length} node(s), e.g. ${v.nodes[0]?.target.join(' ')} :: ${v.nodes[0]?.html.slice(0, 160)}`,
  )
  expect(summary, summary.join('\n')).toEqual([])
  // No horizontal page overflow (UI_UX_SPEC §11): the layout viewport must equal the device width.
  const viewport = page.viewportSize()
  const widths = await page.evaluate(() => ({ inner: window.innerWidth, scroll: document.documentElement.scrollWidth }))
  expect(widths.inner, 'layout viewport widened by overflowing content').toBe(viewport?.width)
  expect(widths.scroll).toBeLessThanOrEqual(widths.inner)
}

export async function shot(page: Page, name: string) {
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/${name}.png`, fullPage: true })
}

/** Add an investment in the Portfolio Studio: from the side library on wide screens, or from the
 * bottom sheet on phones (closed again afterwards). */
export async function studioAdd(page: Page, query: string, name: RegExp) {
  await expect(page.getByRole('region', { name: 'Your portfolio' })).toBeVisible()
  const openSheet = page.getByRole('button', { name: 'Add investments' }).filter({ visible: true })
  const onPhone = (await openSheet.count()) > 0
  if (onPhone) await openSheet.first().click()
  const scope = onPhone ? page.getByRole('dialog', { name: 'Add investments' }) : page.getByRole('complementary', { name: 'Investment library' })
  await scope.getByPlaceholder(/Add an investment/).fill(query)
  await scope.getByRole('list', { name: 'Search results' }).getByRole('button', { name }).first().click()
  if (onPhone) await scope.getByRole('button', { name: 'Done' }).click()
}
