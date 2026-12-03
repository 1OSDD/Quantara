import { describe, expect, it } from 'vitest'
import {
  addShare,
  allocationStatus,
  clampPct,
  isComplete,
  remainingPct,
  removeShare,
  scaleTo100,
  setShare,
  splitEvenly,
  totalPct,
} from './allocation'

const rows = (...p: Array<[string, number]>) => p.map(([symbol, pct]) => ({ symbol, pct }))

describe('allocation arithmetic', () => {
  it('adds a holding with what is unallocated, capped, without touching others', () => {
    const a = addShare(rows(['AAPL', 70]), 'GLD')
    expect(a).toEqual(rows(['AAPL', 70], ['GLD', 20]))
    expect(addShare(rows(['AAPL', 95]), 'GLD')).toEqual(rows(['AAPL', 95], ['GLD', 5]))
    expect(addShare(rows(['AAPL', 100]), 'GLD')).toEqual(rows(['AAPL', 100], ['GLD', 0]))
    expect(addShare(a, 'GLD')).toBe(a) // no duplicates
  })

  it('sets one share and clamps it to 0–100 with two decimals', () => {
    const a = setShare(rows(['A', 50], ['B', 50]), 'A', 61.236)
    expect(a).toEqual(rows(['A', 61.24], ['B', 50]))
    expect(clampPct(140)).toBe(100)
    expect(clampPct(-3)).toBe(0)
    expect(clampPct(Number.NaN)).toBe(0)
  })

  it('reports totals exactly, including over-allocation', () => {
    const a = rows(['A', 33.33], ['B', 33.33], ['C', 33.34])
    expect(totalPct(a)).toBe(100)
    expect(allocationStatus(a)).toBe('complete')
    expect(isComplete(a)).toBe(true)
    const over = rows(['A', 60], ['B', 52])
    expect(remainingPct(over)).toBe(-12)
    expect(allocationStatus(over)).toBe('over')
    expect(allocationStatus([])).toBe('empty')
    expect(isComplete(rows(['A', 100], ['B', 0]))).toBe(false) // a zero share is not a holding
  })

  it('splits evenly into exact hundredths', () => {
    const a = splitEvenly(rows(['A', 0], ['B', 0], ['C', 0]))
    expect(a.map((r) => r.pct)).toEqual([33.34, 33.33, 33.33])
    expect(totalPct(a)).toBe(100)
  })

  it('fills the remainder in proportion, and scales down when over', () => {
    const under = scaleTo100(rows(['A', 30], ['B', 10]))
    expect(under).toEqual(rows(['A', 75], ['B', 25]))
    const over = scaleTo100(rows(['A', 80], ['B', 40]))
    expect(over.map((r) => r.pct)).toEqual([66.67, 33.33])
    expect(totalPct(over)).toBe(100)
    expect(scaleTo100(rows(['A', 0], ['B', 0])).map((r) => r.pct)).toEqual([50, 50])
  })

  it('removes a holding', () => {
    expect(removeShare(rows(['A', 50], ['B', 50]), 'A')).toEqual(rows(['B', 50]))
  })
})
