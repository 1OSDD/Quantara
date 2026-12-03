import { expect, test, type Page } from '@playwright/test'
import { INVESTOR, saveAccountTheme, signIn } from './helpers'

/* Visual review (run on request): E2E_VISUAL_DIR=<folder> pnpm exec playwright test e2e/visual.spec.ts --project=desktop
 * Captures each page in light and dark at the widths of docs/UI_UX_SPEC §11 and fails on any
 * horizontal overflow. Browser emulation only: this is not testing on physical devices. */
const DIR = process.env.E2E_VISUAL_DIR
const WIDTHS = [360, 390, 430, 768, 1024, 1280, 1440, 1920]
const HEIGHT: Record<number, number> = { 360: 780, 390: 844, 430: 932, 768: 1024, 1024: 768, 1280: 800, 1440: 900, 1920: 1080 }

test.skip(!DIR, 'set E2E_VISUAL_DIR to capture the visual review')
test.describe.configure({ mode: 'serial' })

async function setUp(page: Page, theme: 'light' | 'dark', collapsed: boolean) {
  await saveAccountTheme(page, theme)
  await page.evaluate(
    ([t, c]) => {
      localStorage.setItem('quantara.theme', t)
      localStorage.setItem('quantara.sidebar.collapsed', c ? '1' : '0')
    },
    [theme, collapsed] as const,
  )
}

async function capture(page: Page, name: string, width: number) {
  await page.waitForLoadState('networkidle')
  await page.waitForTimeout(250) // let charts finish their first layout
  const w = await page.evaluate(() => ({ inner: window.innerWidth, scroll: document.documentElement.scrollWidth }))
  expect(w.scroll, `${name}: horizontal overflow at ${width}px`).toBeLessThanOrEqual(w.inner)
  await page.screenshot({ path: `${DIR}/${name}.png` })
}

const PAGES: Array<{ slug: string; path: string; auth: boolean }> = [
  { slug: 'welcome', path: '/welcome', auth: false },
  { slug: 'home', path: '/', auth: true },
  { slug: 'markets', path: '/markets', auth: true },
  { slug: 'portfolios', path: '/portfolios', auth: true },
  { slug: 'advisor', path: '/advisor', auth: true },
  { slug: 'settings', path: '/settings', auth: true },
]

for (const theme of ['light', 'dark'] as const) {
  test(`pages at every width, ${theme}`, async ({ page }) => {
    test.setTimeout(240_000)
    await page.goto('/welcome')
    await setUp(page, theme, false)
    for (const p of PAGES.filter((x) => !x.auth)) {
      for (const width of WIDTHS) {
        await page.setViewportSize({ width, height: HEIGHT[width] ?? 900 })
        await page.goto(p.path)
        await capture(page, `${p.slug}-${width}-${theme}`, width)
      }
    }
    await signIn(page, INVESTOR)
    await setUp(page, theme, false)
    for (const p of PAGES.filter((x) => x.auth)) {
      for (const width of WIDTHS) {
        await page.setViewportSize({ width, height: HEIGHT[width] ?? 900 })
        await page.goto(p.path)
        await expect(page.locator('html')).toHaveAttribute('data-theme', theme)
        await capture(page, `${p.slug}-${width}-${theme}`, width)
      }
    }
  })

  test(`collapsed sidebar, ${theme}`, async ({ page }) => {
    await signIn(page, INVESTOR)
    await setUp(page, theme, true)
    for (const width of [1280, 1440, 1920]) {
      await page.setViewportSize({ width, height: HEIGHT[width] ?? 900 })
      await page.goto('/')
      await capture(page, `home-${width}-${theme}-collapsed`, width)
    }
  })
}

test.afterAll(async ({ browser }) => {
  // Leave the shared test account on the system theme, as the other specs expect.
  const page = await browser.newPage()
  await signIn(page, INVESTOR)
  await saveAccountTheme(page, 'system')
  await page.close()
})
