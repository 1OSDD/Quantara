/**
 * Client mirror of the backend `Metric` contract (backend/src/quantara/core/types.py).
 * P1 endpoints will expose it through OpenAPI; until then this mirror is kept in sync by hand
 * and exercised by component tests. Every number shown to a user is wrapped this way.
 */
export const FRESHNESS = [
  'LIVE',
  'DELAYED',
  'END_OF_DAY',
  'MARKET_CLOSED',
  'STALE',
  'CACHED',
  'UNAVAILABLE',
  'REPLAY',
] as const
export type Freshness = (typeof FRESHNESS)[number]

export type PriceBasis = 'split_dividend' | 'reconstructed' | 'split_only'
export type Unit = 'ratio' | 'usd' | 'count' | 'days' | 'bps' | 'index' | 'years' | 'unitless'

/** Mirrors the API's Source model; fields the server omits are absent (generated types mark them optional). */
export interface MetricSource {
  provider?: string | null
  dataset_snapshot?: string | null
  basis?: PriceBasis | null
  method?: string | null
  window?: string | null
}

export interface MetricWarning {
  code: string
  message: string
  assets?: string[]
}

export interface Metric {
  value: number | null
  unit: Unit
  as_of: string | null
  freshness: Freshness
  source: MetricSource
  return_derived: boolean
  warnings: MetricWarning[]
  unavailable_reason?: string | null
}

/** Severity order for the "worst visible state" summary; REPLAY is a mode and always wins. */
const SEVERITY: Record<Exclude<Freshness, 'REPLAY'>, number> = {
  LIVE: 0,
  DELAYED: 1,
  END_OF_DAY: 2,
  MARKET_CLOSED: 3,
  CACHED: 4,
  STALE: 5,
  UNAVAILABLE: 6,
}

export function worstFreshness(states: Freshness[]): Freshness | null {
  if (states.length === 0) return null
  if (states.includes('REPLAY')) return 'REPLAY'
  return (states as Array<Exclude<Freshness, 'REPLAY'>>).reduce((a, b) => (SEVERITY[b] > SEVERITY[a] ? b : a))
}

export const BASIS_LABEL: Record<PriceBasis, { short: string; long: string }> = {
  split_dividend: { short: 'TR', long: 'Total return (provider split- and dividend-adjusted)' },
  reconstructed: { short: 'TR*', long: 'Total return (reconstructed from split-adjusted prices and dividends)' },
  split_only: { short: 'PR', long: 'Price return only — excludes dividends' },
}
