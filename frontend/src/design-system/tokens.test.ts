import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'
import { CONTRAST_REQUIREMENTS, THEMES, contrastRatio, tokens, type ThemeName } from './tokens'

const css = readFileSync(resolve(__dirname, '../styles.css'), 'utf8')

function cssBlock(theme: ThemeName): Record<string, string> {
  const selector = theme === 'light' ? ":root,\n[data-theme='light'] {" : "[data-theme='dark'] {"
  const start = css.indexOf(selector)
  expect(start, `block for ${theme}`).toBeGreaterThanOrEqual(0)
  const body = css.slice(start, css.indexOf('}', start))
  return Object.fromEntries([...body.matchAll(/--([a-z0-9-]+):\s*(#[0-9A-Fa-f]{6});/g)].map((m) => [m[1], m[2]]))
}

describe('design tokens', () => {
  it.each(THEMES)('styles.css matches tokens.ts (%s)', (theme) => {
    const declared = cssBlock(theme)
    for (const [name, value] of Object.entries(tokens[theme])) {
      expect(declared[name]?.toUpperCase(), `--${name}`).toBe(value.toUpperCase())
    }
  })

  it.each(THEMES)('meets WCAG 2.2 AA contrast (%s)', (theme) => {
    const failures = CONTRAST_REQUIREMENTS.map(([fg, bg, min]) => ({
      pair: `${fg} on ${bg}`,
      ratio: contrastRatio(tokens[theme][fg], tokens[theme][bg]),
      min,
    })).filter((r) => r.ratio < r.min)
    expect(failures).toEqual([])
  })

  it('computes known contrast ratios', () => {
    expect(contrastRatio('#000000', '#FFFFFF')).toBeCloseTo(21, 5)
    expect(contrastRatio('#777777', '#FFFFFF')).toBeCloseTo(4.48, 2)
  })
})
