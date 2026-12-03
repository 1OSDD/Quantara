import { describe, expect, it } from 'vitest'
import { followUpSuggestions, holdingLabel, largestSingle, shortName, starterSuggestions, type HoldingLite } from './advisor-suggestions'

// Synthetic holdings for selection logic only.
const concentrated: HoldingLite[] = [
  { symbol: 'AAPL', name: 'Apple Inc.', asset_class: 'equity', weight: 0.55 },
  { symbol: 'VTI', name: 'Vanguard Total Stock Market ETF', asset_class: 'equity', weight: 0.3 },
  { symbol: 'CASH', name: 'Cash', asset_class: 'cash', weight: 0.15 },
]
const moderate: HoldingLite[] = [
  { symbol: 'VTI', name: 'Vanguard Total Stock Market ETF', asset_class: 'equity', weight: 0.3 },
  { symbol: 'NVDA', name: 'NVIDIA Corporation', asset_class: 'equity', weight: 0.15 },
  { symbol: 'AGG', name: 'iShares Core U.S. Aggregate Bond ETF', asset_class: 'bond', weight: 0.55 },
]
const spread: HoldingLite[] = [
  { symbol: 'VTI', name: 'Vanguard Total Stock Market ETF', asset_class: 'equity', weight: 0.6 },
  { symbol: 'AGG', name: 'iShares Core U.S. Aggregate Bond ETF', asset_class: 'bond', weight: 0.4 },
]

describe('advisor suggestions', () => {
  it('names the largest single company, never a fund', () => {
    expect(shortName('Apple Inc.')).toBe('Apple')
    expect(shortName('NVIDIA Corporation')).toBe('NVIDIA')
    expect(shortName('Alphabet Inc. Class A')).toBe('Alphabet')
    expect(holdingLabel({ symbol: 'AAPL', name: 'Apple Inc.' })).toBe('Apple (AAPL)')
    expect(largestSingle(moderate)?.symbol).toBe('NVDA')
    expect(largestSingle(spread)).toBeNull()
  })

  it('offers four starters shaped by the portfolio', () => {
    const c = starterSuggestions(concentrated).map((s) => s.text)
    expect(c).toEqual([
      'Am I investing too much in Apple (AAPL)?',
      'What if Apple (AAPL) falls by 20%?',
      'How can I reduce my concentration risk?',
      'How risky is my portfolio?',
    ])
    expect(starterSuggestions(moderate).map((s) => s.text)).toContain('What if NVIDIA (NVDA) falls by 20%?')
    expect(starterSuggestions(spread).map((s) => s.text)).toContain('Am I well diversified?')
    const none = starterSuggestions([])
    expect(none).toHaveLength(4)
    // Advisor 2.0 drafts portfolios itself (build_portfolio), so the first starter asks it.
    expect(none[0]).toEqual({ text: 'Build me a growth portfolio' })
  })

  it('follows up on what was shown, without repeats, and stops at a proposal', () => {
    const f = followUpSuggestions(['holdings', 'metrics', 'findings'], ['How risky is my portfolio?'], moderate).map((s) => s.text)
    expect(f.length).toBeLessThanOrEqual(3)
    expect(f).not.toContain('How risky is my portfolio?')
    expect(f[0]).toBe('How can I improve my portfolio?')
    expect(followUpSuggestions(['scenario'], ['How can I make my portfolio safer'], moderate).map((s) => s.text)).toEqual([
      'How would my portfolio have done in past crashes?',
    ])
    expect(followUpSuggestions(['proposal'], [], moderate)).toEqual([])
    // After better mixes were shown, no reworded "improve" question is offered again.
    const afterImprove = followUpSuggestions(['holdings', 'metrics', 'findings', 'alternatives'], ['How could I improve my portfolio?'], moderate)
    expect(afterImprove.map((s) => s.text).filter((t) => /improve|safer/i.test(t))).toEqual([])
    expect(afterImprove.length).toBeGreaterThan(0)
  })
})
