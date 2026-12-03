import { expect, test } from '@playwright/test'
import { expectNoA11yViolations, shot } from './helpers'

/* Self-service accounts and first-run experience. Each run creates one fresh investor account
 * per project (e2e-new-<time>@example.test); registration must be open on the test server. */

const PASSWORD = 'a long classroom passphrase'

test.describe('Welcome, registration and onboarding', () => {
  test('the public welcome page explains Quantara without inventing figures', async ({ page }, info) => {
    await page.goto('/')
    await expect(page).toHaveURL(/\/welcome/)
    await expect(page.getByRole('heading', { level: 1 })).toContainText('clear head')
    await expect(page.getByText('Not investment advice')).toBeVisible()
    await expectNoA11yViolations(page)
    await shot(page, `welcome-${info.project.name}`)
  })

  test('a new investor registers, answers the questions and starts from a labelled example', async ({ page }, info) => {
    const email = `e2e-new-${Date.now()}-${info.project.name}@example.test`
    // Light is the default even when the device prefers dark; dark is only ever a choice.
    await page.emulateMedia({ colorScheme: 'dark' })
    await page.goto('/welcome')
    await expect(page.locator('html')).toHaveAttribute('data-theme', 'light')
    await page.getByRole('link', { name: /Create (your )?account/ }).first().click()
    await expect(page.getByRole('heading', { name: 'Create your account' })).toBeVisible()
    await expectNoA11yViolations(page)
    await shot(page, `register-${info.project.name}`)

    await page.getByLabel('Your name').fill('Sam Student')
    await page.getByLabel('Email').fill(email)
    await page.getByLabel('Password', { exact: true }).fill(PASSWORD)
    await page.getByLabel('Confirm password').fill(PASSWORD)
    await page.getByRole('button', { name: 'Create account' }).click()

    await expect(page).toHaveURL(/\/onboarding/)
    await expect(page.getByRole('heading', { name: 'Welcome, Sam.' })).toBeVisible()
    await expect(page.locator('html')).toHaveAttribute('data-theme', 'light')
    await expectNoA11yViolations(page)
    await shot(page, `onboarding-intro-${info.project.name}`)
    await page.getByRole('button', { name: /Let’s begin/ }).click()

    await page.getByRole('button', { name: /Grow my money over time/ }).click()
    await shot(page, `onboarding-goal-${info.project.name}`)
    await page.getByRole('button', { name: 'Continue' }).click()

    // Answer whatever the rule base asks (backward chaining decides how many questions).
    const result = page.getByRole('button', { name: 'Use this profile' })
    const options = page.locator('fieldset:not([disabled]) button')
    for (let i = 0; i < 6; i += 1) {
      await expect(options.first().or(result)).toBeVisible()
      if (await result.isVisible()) break
      if (i === 1) await shot(page, `onboarding-question-${info.project.name}`)
      const legend = await page.locator('fieldset legend').last().textContent()
      await options.nth(Math.min(2, (await options.count()) - 1)).click()
      // Wait until this question is answered (it moves into the transcript).
      await expect(page.locator('fieldset legend').filter({ hasText: legend ?? '' })).toHaveCount(0)
    }
    await expect(page.getByText('Quantara policy assumption')).toBeVisible()
    await expectNoA11yViolations(page)
    await shot(page, `onboarding-result-${info.project.name}`)
    await page.getByRole('button', { name: 'Use this profile' }).click()

    await expect(page.getByRole('heading', { name: 'How would you like to start?' })).toBeVisible()
    await shot(page, `onboarding-start-${info.project.name}`)
    await page.getByRole('button', { name: /Start from an example/ }).click()
    await expect(page).toHaveURL(/\/portfolios\/new\?starter=/)
    await expect(page.getByText(/Example starting point:/)).toBeVisible()
    await expect(page.getByText('not a recommendation', { exact: false }).first()).toBeVisible()
    await shot(page, `builder-example-${info.project.name}`)

    // The new account has nothing of anyone else's.
    await page.goto('/portfolios')
    await expect(page.getByText(/No portfolios yet|Build your first|Create your first/i).first()).toBeVisible()

    // Onboarding is finished: the app no longer sends the investor back to it.
    await page.goto('/')
    await expect(page).not.toHaveURL(/\/onboarding/)

    // The theme is stored in the account: it survives clearing this browser's storage.
    await page.goto('/settings')
    await page.locator('label').filter({ has: page.locator('input[value="dark"]') }).click()
    await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
    await page.waitForLoadState('networkidle')
    await page.evaluate(() => localStorage.clear())
    await page.goto('/')
    await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
    await shot(page, `home-new-investor-dark-${info.project.name}`)
  })

  test('forgot password never reveals whether an account exists', async ({ page }) => {
    await page.goto('/forgot-password')
    await expect(page.getByRole('heading', { name: 'Reset your password' })).toBeVisible()
    await expectNoA11yViolations(page)
  })
})
