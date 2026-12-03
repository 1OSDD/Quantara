import { describe, expect, it } from 'vitest'
import { evenPercents, parsePercent } from './weights'

describe('evenPercents', () => {
  it('always sums to exactly 100 within the backend tolerance', () => {
    for (let n = 1; n <= 60; n++) {
      const p = evenPercents(n)
      expect(p).toHaveLength(n)
      const weights = p.map((x) => x / 100)
      expect(Math.abs(weights.reduce((a, b) => a + b, 0) - 1)).toBeLessThanOrEqual(1e-6)
      expect(p.every((x) => x > 0)).toBe(true)
    }
  })
  it('splits three ways as 33.33 / 33.33 / 33.34', () => {
    expect(evenPercents(3)).toEqual([33.33, 33.33, 33.34])
  })
})

describe('parsePercent', () => {
  it('accepts comma decimals and rejects text', () => {
    expect(parsePercent('12,5')).toBe(12.5)
    expect(parsePercent('abc')).toBeNaN()
    expect(parsePercent('')).toBeNaN()
  })
})
