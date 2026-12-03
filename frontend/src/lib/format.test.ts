import { describe, expect, it } from 'vitest'
import {
  EM_DASH,
  MINUS,
  formatBasisPoints,
  formatEt,
  formatIsoDate,
  formatPercent,
  formatPrice,
  formatRatio,
  shortHash,
} from './format'

describe('number formatting (UI_UX_SPEC §8)', () => {
  it('uses a true minus sign and explicit plus for signed changes', () => {
    expect(formatPercent(-0.128, { dp: 2 })).toBe(`${MINUS}12.80%`)
    expect(formatPercent(0.034, { signed: true })).toBe('+3.4%')
    expect(formatRatio(-0.87)).toBe(`${MINUS}0.87`)
  })

  it('never renders a missing value as zero', () => {
    for (const v of [null, undefined, Number.NaN, Number.POSITIVE_INFINITY]) {
      expect(formatPercent(v)).toBe(EM_DASH)
      expect(formatPrice(v)).toBe(EM_DASH)
      expect(formatRatio(v)).toBe(EM_DASH)
    }
  })

  it('does not print a signed zero', () => {
    expect(formatPercent(-0.00001, { signed: true })).toBe('0.0%')
  })

  it('formats prices with 2 dp at or above $1 and 4 dp below', () => {
    expect(formatPrice(412.381)).toBe('$412.38')
    expect(formatPrice(0.123456)).toBe('$0.1235')
    expect(formatPrice(-5)).toBe(`${MINUS}$5.00`)
  })

  it('formats basis points as signed integers', () => {
    expect(formatBasisPoints(0.0125)).toBe('+125 bp')
    expect(formatBasisPoints(-0.0003)).toBe(`${MINUS}3 bp`)
  })

  it('formats dates and exchange times', () => {
    expect(formatIsoDate('2026-11-27T21:00:00Z')).toBe('2026-11-27')
    expect(formatIsoDate('not a date')).toBe(EM_DASH)
    expect(formatEt('2026-12-01T14:30:00Z')).toBe('09:30 ET')
    expect(formatEt('2026-12-01T14:30:00Z', { weekday: true })).toBe('Tue 09:30 ET')
    expect(shortHash('abcdef0123456789', 6)).toBe('abcdef…')
    expect(shortHash(null)).toBe(EM_DASH)
  })
})
