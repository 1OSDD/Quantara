/** Split 100% across `n` holdings in steps of 0.01%, giving any remainder to the last one. */
export function evenPercents(n: number): number[] {
  if (n <= 0) return []
  const base = Math.floor(10000 / n) / 100
  const last = Math.round((100 - base * (n - 1)) * 100) / 100
  return Array.from({ length: n }, (_, i) => (i === n - 1 ? last : base))
}

/** Parse a user-typed percentage ("12,5" or "12.5"); NaN when it is not a number. */
export function parsePercent(s: string): number {
  if (s.trim() === '') return NaN
  const n = Number(s.replace(',', '.'))
  return Number.isFinite(n) ? n : NaN
}
