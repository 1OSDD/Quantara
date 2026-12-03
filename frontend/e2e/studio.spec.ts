import { expect, test, type Page } from '@playwright/test'
import { expectNoA11yViolations, shot, signIn } from './helpers'

/* Portfolio Studio: real interactions (drag and drop, buttons, slider, typed shares, undo).
 * Set E2E_STUDIO_DIR to also save a step-by-step screenshot demonstration. */
const DIR = process.env.E2E_STUDIO_DIR

async function step(page: Page, name: string) {
  if (!DIR) return
  await page.evaluate(() => Promise.all(document.getAnimations().map((a) => a.finished.catch(() => undefined))))
  await page.screenshot({ path: `${DIR}/${name}.png` })
}

const library = (page: Page) => page.getByRole('complementary', { name: 'Investment library' })
const share = (page: Page, name: RegExp) => page.getByRole('textbox', { name })

test.describe('Portfolio Studio', () => {
  test('desktop: drag investments in, shape the mix, undo, check the draft', async ({ page }, info) => {
    test.skip(info.project.name === 'mobile', 'drag and drop is the desktop interaction; mobile has its own test')
    await signIn(page)
    await page.goto('/portfolios/new')
    await expect(page.getByText('Nothing added yet')).toBeVisible()
    await step(page, '01-empty')

    // Drag Apple and NVIDIA from the library into the portfolio.
    // Drop onto the allocation ring, which stays in view (the sticky library would move if the
    // page scrolled mid-drag).
    const drop = page.getByRole('region', { name: 'Your portfolio' }).getByText(/Nothing added yet|left to place/)
    await library(page).getByText('Apple Inc.', { exact: true }).dragTo(drop)
    await expect(share(page, /Exact share of Apple/)).toHaveValue('20')
    await library(page).getByText('NVIDIA Corporation', { exact: true }).dragTo(drop)
    await expect(share(page, /Exact share of NVIDIA/)).toHaveValue('20')
    await step(page, '02-dragged-apple-nvidia')

    // Click-to-add from search: gold and a bond fund.
    await library(page).getByPlaceholder(/Add an investment/).fill('gold')
    await library(page).getByRole('button', { name: /Add SPDR Gold/ }).first().click()
    await library(page).getByPlaceholder(/Add an investment/).fill('AGG')
    await library(page).getByRole('button', { name: /Add iShares Core U\.S\. Aggregate Bond/ }).click()
    await expect(page.getByText('20% left to place')).toBeVisible()
    await step(page, '03-added-gold-bonds')

    // Exact entry overshoots 100%: the Studio says so and offers to scale down.
    const apple = share(page, /Exact share of Apple/)
    await apple.fill('65')
    await apple.press('Enter')
    await expect(page.getByText('25% too much')).toBeVisible()
    await step(page, '04-over-allocated')
    await page.getByRole('button', { name: 'Scale down to 100%' }).click()
    await expect(page.getByText('Fully allocated')).toBeVisible()

    // Steppers and the keyboard-operable slider change only that holding.
    const nvdaBefore = await share(page, /Exact share of NVIDIA/).inputValue()
    await page.getByRole('button', { name: 'Lower SPDR Gold Shares by 1%' }).click()
    await expect(share(page, /Exact share of NVIDIA/)).toHaveValue(nvdaBefore)
    await page.getByRole('slider', { name: 'Share of NVIDIA Corporation' }).focus()
    for (let i = 0; i < 4; i++) await page.keyboard.press('ArrowRight') // 4 × 0.5% = +2%
    await expect(page.getByText('1% too much')).toBeVisible() // −1% gold, +2% NVIDIA
    await page.getByRole('button', { name: 'Scale down to 100%' }).click()
    await expect(page.getByText('Fully allocated')).toBeVisible()

    // Remove, then undo.
    await page.getByRole('button', { name: 'Remove NVIDIA Corporation' }).click()
    await expect(page.getByText('Removed NVIDIA Corporation')).toBeVisible()
    await step(page, '05-removed-with-undo')
    await page.getByRole('status').getByRole('button', { name: 'Undo' }).click()
    await expect(share(page, /Exact share of NVIDIA/)).toBeVisible()

    // The draft check runs on the complete mix (debounced) and is labelled as a draft.
    await expect(page.getByText('Typical yearly swing', { exact: true }).filter({ visible: true })).toBeVisible({ timeout: 30_000 })
    await expect(page.getByText('Not saved · past year of prices').filter({ visible: true })).toBeVisible()
    await step(page, '06-draft-check')
    await expectNoA11yViolations(page)
    await shot(page, `studio-${info.project.name}`)

    // Human approval stays: creating leads to the review, not a saved portfolio.
    await page.getByRole('button', { name: 'Create and review' }).click()
    await expect(page.getByRole('heading', { name: 'Review your new portfolio' })).toBeVisible()
    await step(page, '07-review-before-approval')
  })

  test('mobile: tap to add from a sheet, shape with touch controls', async ({ page }, info) => {
    test.skip(info.project.name !== 'mobile', 'touch flow')
    await signIn(page)
    await page.goto('/portfolios/new')
    await page.getByRole('button', { name: 'Add investments' }).first().click()
    const sheet = page.getByRole('dialog', { name: 'Add investments' })
    await expect(sheet).toBeVisible()
    await step(page, 'm01-sheet')
    await sheet.getByRole('button', { name: /Add Apple Inc\./ }).click()
    await sheet.getByRole('button', { name: /Add Microsoft/ }).click()
    await sheet.getByRole('button', { name: 'Gold', exact: true }).click()
    await sheet.getByRole('button', { name: /Add SPDR Gold/ }).first().click()
    await expect(sheet.getByText('3 added · 40% left to place')).toBeVisible()
    await step(page, 'm02-added-in-sheet')
    await sheet.getByRole('button', { name: 'Done' }).click()
    await page.getByRole('button', { name: /Fill the remaining 40% in proportion/ }).click()
    await expect(page.getByText('Fully allocated')).toBeVisible()
    await expect(page.getByText('Typical yearly swing', { exact: true }).filter({ visible: true })).toBeVisible({ timeout: 30_000 })
    await step(page, 'm03-complete')
    await expectNoA11yViolations(page)
    await shot(page, `studio-${info.project.name}`)
  })
})
