import { expect, test, type Page } from '@playwright/test'
import { ADMIN, INVESTOR, shot, signIn } from './helpers'

/**
 * Screenshot tour of every major page (investor journey, then the Intelligence Lab), on the
 * real running app. Each page is also checked for technical terms that must never reach investors.
 */
const FORBIDDEN = [
  'James-Stein',
  'shrinkage',
  'tangency',
  'PostgreSQL',
  'hash chain',
  'ADR-',
  'Phase P',
  'solver',
  'Clarabel',
  'CVXPY',
  'OpenRouter',
  'JSON',
  'API key',
  'rule_id',
  'RSK-',
  'tool call',
  'Ledoit',
]

async function investorClean(page: Page) {
  const text = await page.locator('main').innerText()
  for (const term of FORBIDDEN) expect(text, `"${term}" visible to an investor on ${page.url()}`).not.toContain(term)
}

async function visit(page: Page, path: string, name: string, project: string, wait?: string | RegExp) {
  await page.goto(path)
  await page.waitForLoadState('networkidle')
  if (wait) await expect(page.getByText(wait).first()).toBeVisible({ timeout: 30_000 })
  await shot(page, `${project}-${name}`)
}

test.describe('screenshot tour', () => {
  test.setTimeout(240_000)

  test('investor pages', async ({ page }, info) => {
    test.skip(!INVESTOR.email, 'E2E_INVESTOR_EMAIL not set')
    const p = info.project.name
    await signIn(page, INVESTOR)
    await visit(page, '/', 'home', p)
    await investorClean(page)
    await visit(page, '/markets', 'markets', p)
    await investorClean(page)
    await visit(page, '/markets/asset?symbol=BTC%2FUSD', 'asset-btc', p)
    await investorClean(page)
    await visit(page, '/portfolios', 'portfolios', p)
    await investorClean(page)
    await visit(page, '/portfolios/new', 'builder', p)
    await investorClean(page)
    await page.getByRole('button', { name: /Simple three-fund mix/ }).click()
    // The Studio's draft check runs by itself once the mix adds up to 100%.
    await expect(page.getByText('Typical yearly swing', { exact: true }).filter({ visible: true })).toBeVisible({ timeout: 60_000 })
    await page.waitForLoadState('networkidle')
    await shot(page, `${p}-builder-checked`)
    await investorClean(page)
    let list = (await (await page.request.get('/api/v1/portfolios')).json()) as Array<{ id: string; holdings: unknown[] }>
    if (!list.some((x) => x.holdings.length > 0)) {
      // The tour needs one approved portfolio; it uses the assets with real stored prices.
      const me = (await (await page.request.get('/api/v1/auth/me')).json()) as { csrf_token: string }
      const headers = { 'X-CSRF-Token': me.csrf_token }
      const holdings = [
        { symbol: 'BTC/USD', weight: 0.6 },
        { symbol: 'ETH/USD', weight: 0.25 },
        { symbol: 'CASH', weight: 0.15 },
      ]
      const pr = await page.request.post('/api/v1/portfolios', { headers, data: { name: 'Crypto core', holdings } })
      expect(pr.ok()).toBeTruthy()
      const prop = (await pr.json()) as { id: string }
      expect((await page.request.post(`/api/v1/proposals/${prop.id}/approve`, { headers })).ok()).toBeTruthy()
      list = (await (await page.request.get('/api/v1/portfolios')).json()) as typeof list
    }
    const pf = list.find((x) => x.holdings.length > 0)
    if (pf) {
      await visit(page, `/portfolios/${pf.id}`, 'portfolio', p)
      await investorClean(page)
      await visit(page, `/portfolios/${pf.id}/improve`, 'improve', p)
      await investorClean(page)
      await page.getByRole('button', { name: 'Compare options' }).click()
      await expect(page.getByRole('heading', { name: 'Requirements respected' })).toBeVisible({ timeout: 90_000 })
      await page.waitForLoadState('networkidle')
      await shot(page, `${p}-improve-results`)
      await investorClean(page)
      await visit(page, `/portfolios/${pf.id}/scenarios`, 'scenarios', p)
      await page.getByRole('button', { name: /Bitcoin/ }).first().click()
      await page.waitForLoadState('networkidle')
      await shot(page, `${p}-scenarios-shock`)
      await investorClean(page)
    }
    await visit(page, '/advisor', 'advisor', p)
    // Saved chats (kept in the account, so they persist between runs) can share this title;
    // pick the visible suggestion (phones and desktop render separate lists), not a history entry.
    await page
      .locator('button:not([aria-label="Conversation history"] button)')
      .filter({ hasText: /^How risky is my portfolio\?$/, visible: true })
      .first()
      .click()
    // The answer arrives with its risk card (a typed block drawn from the risk engine's result).
    await expect(page.locator('main').getByText(/checks run for a/).first()).toBeVisible({ timeout: 90_000 })
    await shot(page, `${p}-advisor-answer`)
    await investorClean(page)
    await page.getByLabel('Ask about your portfolio').fill('What if Bitcoin fell 30%?')
    await page.keyboard.press('Enter')
    await expect(page.locator('main').getByText('Estimated change for the portfolio').last()).toBeVisible({ timeout: 90_000 })
    await shot(page, `${p}-advisor-scenario`)
    await investorClean(page)
    // Only the conversation scrolls: the composer stays on screen and nothing overflows sideways.
    const box = await page.getByLabel('Ask about your portfolio').boundingBox()
    const vh = page.viewportSize()?.height ?? 0
    expect(box && box.y + box.height <= vh).toBeTruthy()
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
    expect(overflow).toBeLessThanOrEqual(0)
    await page.getByText('How this answer was made').last().click()
    await shot(page, `${p}-advisor-details`)
    await investorClean(page)
    await visit(page, '/profile', 'profile', p)
    await investorClean(page)
    await visit(page, '/settings', 'settings', p)
    await investorClean(page)
  })

  test('intelligence lab pages', async ({ page }, info) => {
    const p = info.project.name
    await signIn(page, ADMIN)
    for (const [path, name] of [
      ['/agents', 'lab-agents'],
      ['/inspector', 'lab-inspector'],
      ['/knowledge', 'lab-knowledge'],
      ['/csp', 'lab-csp'],
      ['/governance', 'lab-governance'],
      ['/evaluation', 'lab-evaluation'],
      ['/data-sources', 'lab-data'],
      ['/system', 'lab-system'],
    ] as const) {
      await visit(page, path, name, p)
    }
  })

  test('sign-in page', async ({ page }, info) => {
    await page.goto('/login')
    await page.waitForLoadState('networkidle')
    await shot(page, `${info.project.name}-login`)
  })
})
