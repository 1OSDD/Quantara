import { expect, test } from '@playwright/test'
import { INVESTOR, expectNoA11yViolations, setTheme, shot, signIn } from './helpers'

test.describe('Shell and access', () => {
  test('anonymous visitors are redirected to sign in', async ({ page }, info) => {
    await page.goto('/portfolios')
    await expect(page).toHaveURL(/\/login\?redirect=/)
    await expect(page.getByRole('heading', { name: 'Sign in' })).toBeVisible()
    await expectNoA11yViolations(page)
    await shot(page, `login-${info.project.name}`)
  })

  test('wrong password shows a plain-language error', async ({ page }) => {
    await page.goto('/login')
    // Unique per run: the server throttles an address after five failures (by design).
    await page.getByLabel('Email').fill(`nobody-${Date.now()}@example.test`)
    await page.getByLabel('Password', { exact: true }).fill('definitely-not-right')
    await page.getByRole('button', { name: 'Sign in' }).click()
    await expect(page.getByRole('alert')).toContainText('Email or password is incorrect')
  })

  for (const theme of ['light', 'dark'] as const) {
    test(`home speaks plain language (${theme})`, async ({ page }, info) => {
      await signIn(page)
      await setTheme(page, theme)
      await expect(page.getByRole('heading', { level: 1, name: /Good (morning|afternoon|evening)/ })).toBeVisible()
      await expect(
        page.getByRole('heading', { name: /What needs attention|Better decisions begin/ }).first(),
      ).toBeVisible()
      // No infrastructure or roadmap vocabulary on investor pages.
      await expect(page.locator('main')).not.toContainText(/PostgreSQL|Database|hash chain|ADR-|Phase P\d|P\d · planned/i)
      await expectNoA11yViolations(page)
      await shot(page, `home-${theme}-${info.project.name}`)
    })
  }

  test('investors do not see or open the technical area', async ({ page }) => {
    test.skip(!INVESTOR.email, 'E2E_INVESTOR_EMAIL not set')
    await signIn(page, INVESTOR)
    await expect(page.getByRole('link', { name: 'Inspector' })).toHaveCount(0)
    for (const path of ['/governance', '/inspector', '/knowledge', '/data-sources', '/system', '/csp', '/agents', '/evaluation']) {
      await page.goto(path)
      await expect(page).toHaveURL(/\/$/)
    }
  })
})

test.describe('Investor flows', () => {
  test('markets list and asset detail', async ({ page }, info) => {
    await signIn(page)
    await page.goto('/markets')
    // Opens on the market overview; ETF proxies are labelled as such, never as index levels.
    await expect(page.getByRole('heading', { name: 'Major markets' })).toBeVisible()
    await expect(page.getByText('Via SPY (ETF)')).toBeVisible()
    await expect(page.getByText(/Prices are available for/)).toHaveCount(0) // diagnostics live in the Lab
    await page.getByRole('link', { name: 'Stocks', exact: true }).click()
    await expect(page.getByRole('table', { name: 'Investments' })).toBeVisible()
    await page.getByPlaceholder(/Search by name or symbol/).fill('bitcoin')
    await page.getByRole('link', { name: /Bitcoin \(BTC\/USD\)/ }).click()
    await expect(page).toHaveURL(/\/markets\/asset\?symbol=BTC/)
    await expect(page.getByRole('heading', { level: 1, name: 'Bitcoin' })).toBeVisible()
    await expectNoA11yViolations(page)
    await shot(page, `asset-${info.project.name}`)
  })

  test('profile questions lead to a suggested profile', async ({ page }, info) => {
    await signIn(page)
    await page.goto('/profile')
    const reviewing = page.getByRole('button', { name: 'Answer the questions again' })
    if (await reviewing.isVisible()) await reviewing.click()
    // Either single answer below decides the careful profile on its own (goal-driven: no more questions).
    await page.getByRole('button', { name: /^(Within 2 years|Sell everything to avoid further losses)$/ }).click()
    await expect(page.getByRole('heading', { name: /Suggested profile: Careful/ })).toBeVisible()
    await expectNoA11yViolations(page)
    await shot(page, `profile-${info.project.name}`)
  })

  test('a new portfolio waits for approval, then shows its risk check', async ({ page }, info) => {
    await signIn(page)
    await page.goto('/portfolios/new')
    const add = page.getByPlaceholder(/Add an investment/)
    for (const sym of ['BTC/USD', 'CASH']) {
      await add.fill(sym === 'CASH' ? 'cash' : 'bitcoin')
      await page.getByRole('list', { name: 'Search results' }).getByRole('button', { name: new RegExp(sym.replace('/', '\\/')) }).first().click()
    }
    await page.getByRole('button', { name: 'Split evenly' }).click()
    await page.getByRole('button', { name: 'Create and review' }).click()
    await expect(page.getByRole('heading', { name: 'Review your new portfolio' })).toBeVisible()
    await page.getByRole('button', { name: 'Approve' }).click()
    await expect(page.getByRole('heading', { name: 'All risk checks' })).toBeVisible({ timeout: 30_000 })
    await expectNoA11yViolations(page)
    await shot(page, `portfolio-${info.project.name}`)
  })

  test('improving a portfolio suggests mixes and needs approval', async ({ page }, info) => {
    await signIn(page)
    await page.goto('/portfolios/new')
    const add = page.getByPlaceholder(/Add an investment/)
    for (const [q, sym] of [['bitcoin', 'BTC/USD'], ['cash', 'CASH']] as const) {
      await add.fill(q)
      await page.getByRole('list', { name: 'Search results' }).getByRole('button', { name: new RegExp(sym.replace('/', '\\/')) }).first().click()
    }
    await page.getByRole('button', { name: 'Split evenly' }).click()
    await page.getByRole('button', { name: 'Create and review' }).click()
    await page.getByRole('button', { name: 'Approve' }).click()
    await page.getByRole('link', { name: 'Improve' }).click()
    await expect(page.getByRole('heading', { name: 'Improve this portfolio' })).toBeVisible()
    await page.getByRole('button', { name: 'Compare options' }).click()
    await expect(page.getByRole('heading', { name: 'Your portfolio now vs. an alternative' })).toBeVisible({ timeout: 30_000 })
    await expect(page.getByText('Suggested', { exact: true })).toBeVisible()
    await expect(page.locator('main')).toContainText('not forecasts')
    await expectNoA11yViolations(page)
    await shot(page, `improve-${info.project.name}`)
    await page.getByRole('button', { name: 'Review this change' }).click()
    await expect(page.getByRole('heading', { name: 'Review proposed changes' })).toBeVisible()
  })

  test('the advisor answers with typed visuals, keeps the composer in view and is accessible', async ({ page }, info) => {
    await signIn(page)
    await page.goto('/advisor')
    await page.waitForLoadState('networkidle')
    const input = page.getByLabel('Ask about your portfolio')
    await input.fill('How risky is my portfolio?')
    await page.keyboard.press('Enter')
    // Real progress: a step label appears while the engine runs, then the verified answer.
    await expect(page.locator('main').getByText(/checks run for a/).first()).toBeVisible({ timeout: 90_000 })
    await expect(page.locator('main')).not.toContainText('[[viz')
    await input.fill('What is an ETF?')
    await page.keyboard.press('Enter')
    await expect(page.getByRole('article', { name: 'Advisor answer' })).toHaveCount(2, { timeout: 90_000 })
    const box = await input.boundingBox()
    expect(box && box.y + box.height <= (page.viewportSize()?.height ?? 0)).toBeTruthy()
    await expectNoA11yViolations(page)
    await shot(page, `advisor-${info.project.name}`)
    // A saved chat reopens from history after a reload (stored on this device only).
    await page.reload()
    if (info.project.name === 'desktop') {
      await page.getByRole('complementary', { name: 'Conversation history' }).getByRole('button', { name: /How risky is my portfolio/ }).first().click()
      await expect(page.getByRole('article', { name: 'Advisor answer' })).toHaveCount(2)
    }
  })
})

test.describe('Technical area', () => {
  test('system health, governance and data sources', async ({ page }, info) => {
    await signIn(page)
    await page.goto('/system')
    await expect(page.getByRole('heading', { name: 'System health' })).toBeVisible()
    await expect(page.getByText('Single-instance lock')).toBeVisible()
    await page.goto('/governance')
    await expect(page.getByText('Chain intact')).toBeVisible()
    // The table shows the latest records (newest first); the genesis record leaves the first page as
    // the chain grows, and the whole chain is verified by "Chain intact" above.
    await expect(page.getByRole('table', { name: 'Decision records' })).toContainText(
      /chain_genesis|proposal_created|proposal_decided|recommendation|profile_derived/,
    )
    await expect(page.getByRole('table', { name: 'Audit events' })).toContainText('auth.login')
    await expectNoA11yViolations(page)
    await page.goto('/data-sources')
    await expect(page.getByRole('heading', { name: /Alpaca Markets/ })).toBeVisible()
    await expect(page.locator('main')).toContainText('Not built yet')
    await expect(page.locator('main')).not.toContainText('in P1')
    await expect(page.locator('body')).not.toContainText(/(^|[^a-z])sk-[A-Za-z0-9_-]{8,}|secret_key|api_key=/i)
    await shot(page, `data-sources-${info.project.name}`)
  })

  test('knowledge base and inspector', async ({ page }, info) => {
    await signIn(page)
    await page.goto('/knowledge')
    await expect(page.getByText('RSK-CONC-001', { exact: true })).toBeVisible()
    await page.goto('/inspector')
    await expect(page.getByRole('heading', { name: 'Recent traces' })).toBeVisible()
    await expectNoA11yViolations(page)
    await shot(page, `inspector-${info.project.name}`)
  })

  test('CSP explorer compares algorithms on a lecture problem', async ({ page }, info) => {
    await signIn(page)
    await page.goto('/csp')
    await page.getByRole('radio', { name: /4-houses puzzle/ }).check()
    await page.getByRole('button', { name: 'Run' }).click()
    const table = page.getByRole('table', { name: 'Algorithm counters' })
    await expect(table).toContainText('A=3, B=4, C=2, D=1')
    await expect(page.getByRole('list', { name: 'A1 search tree' })).toBeVisible()
    await expectNoA11yViolations(page)
    await shot(page, `csp-${info.project.name}`)
  })

  test('settings switches theme and persists it', async ({ page }, info) => {
    await signIn(page)
    await page.goto('/settings')
    await page.getByText('Dark', { exact: true }).click()
    await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
    await page.reload()
    await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
    await expectNoA11yViolations(page)
    await shot(page, `settings-${info.project.name}`)
  })

  test('command palette navigates by keyboard', async ({ page }, info) => {
    test.skip(info.project.name === 'mobile', 'keyboard shortcut is a desktop affordance')
    await signIn(page)
    await expect(page.getByRole('button', { name: /Search or jump to/ })).toBeVisible()
    await page.keyboard.press('Control+k')
    await expect(page.getByRole('dialog')).toBeVisible()
    await page.keyboard.type('markets')
    await page.keyboard.press('Enter')
    await expect(page).toHaveURL(/\/markets/)
  })

  test('sign out ends the session', async ({ page }) => {
    await signIn(page)
    await page.getByRole('button', { name: 'Account menu' }).click()
    await page.getByRole('menuitem', { name: 'Sign out' }).click()
    await expect(page).toHaveURL(/\/login/)
    await page.goto('/')
    await expect(page).toHaveURL(/\/welcome/)
    await page.goto('/portfolios')
    await expect(page).toHaveURL(/\/login\?redirect=/)
  })
})
