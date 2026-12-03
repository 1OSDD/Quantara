/* Allocation arithmetic for the Portfolio Studio. Shares are percentages held as hundredths
 * (integers internally), so totals are exact and never drift through floating point. Nothing
 * here changes a share the investor did not act on, except the explicit whole-mix actions
 * (split evenly, proportional fill/scale), which the interface names before they run. */

export interface Share {
  symbol: string
  /** Percent of the portfolio, 0–100, at most two decimals. */
  pct: number
}

const UNITS = 10000 // 100.00% in hundredths

const toUnits = (pct: number) => Math.round(pct * 100)
const fromUnits = (u: number) => u / 100

export const clampPct = (pct: number) => fromUnits(Math.min(UNITS, Math.max(0, toUnits(Number.isFinite(pct) ? pct : 0))))

export function totalPct(rows: Share[]): number {
  return fromUnits(rows.reduce((s, r) => s + toUnits(r.pct), 0))
}

/** Unallocated share (negative when over 100%). */
export function remainingPct(rows: Share[]): number {
  return fromUnits(UNITS - toUnits(totalPct(rows)))
}

export type AllocationStatus = 'empty' | 'under' | 'complete' | 'over'

export function allocationStatus(rows: Share[]): AllocationStatus {
  if (rows.length === 0) return 'empty'
  const t = toUnits(totalPct(rows))
  return t === UNITS ? 'complete' : t > UNITS ? 'over' : 'under'
}

/** Ready to check or submit: exactly 100% and every holding has a share. */
export function isComplete(rows: Share[]): boolean {
  return allocationStatus(rows) === 'complete' && rows.every((r) => toUnits(r.pct) > 0)
}

/** Add a holding. It starts with what is unallocated, up to `cap`; other shares are untouched. */
export function addShare(rows: Share[], symbol: string, cap = 20): Share[] {
  if (rows.some((r) => r.symbol === symbol)) return rows
  const free = Math.max(0, toUnits(remainingPct(rows)))
  return [...rows, { symbol, pct: fromUnits(Math.min(free, toUnits(cap))) }]
}

/** Set one holding's share; only that holding changes. */
export function setShare(rows: Share[], symbol: string, pct: number): Share[] {
  return rows.map((r) => (r.symbol === symbol ? { ...r, pct: clampPct(pct) } : r))
}

export function removeShare(rows: Share[], symbol: string): Share[] {
  return rows.filter((r) => r.symbol !== symbol)
}

/** Largest-remainder apportionment of 100.00% over non-negative weights. */
function apportion(weights: number[]): number[] {
  const sum = weights.reduce((s, w) => s + w, 0)
  if (weights.length === 0) return []
  const exact = sum > 0 ? weights.map((w) => (w / sum) * UNITS) : weights.map(() => UNITS / weights.length)
  const floors = exact.map(Math.floor)
  let left = UNITS - floors.reduce((s, f) => s + f, 0)
  const order = exact.map((e, i) => [e - Math.floor(e), i] as const).sort((a, b) => b[0] - a[0] || a[1] - b[1])
  for (const [, i] of order) {
    if (left <= 0) break
    floors[i]! += 1
    left -= 1
  }
  return floors.map(fromUnits)
}

/** Equal shares summing to exactly 100%. */
export function splitEvenly(rows: Share[]): Share[] {
  const parts = apportion(rows.map(() => 1))
  return rows.map((r, i) => ({ ...r, pct: parts[i]! }))
}

/** Bring the total to exactly 100% keeping the holdings' proportions: fills what is left when
 * under, scales down when over. With no shares set yet it splits evenly. */
export function scaleTo100(rows: Share[]): Share[] {
  const parts = apportion(rows.map((r) => Math.max(0, toUnits(r.pct))))
  return rows.map((r, i) => ({ ...r, pct: parts[i]! }))
}
