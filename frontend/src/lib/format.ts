/**
 * Number and date formatting (docs/UI_UX_SPEC.md §8).
 * - True minus sign (U+2212) for negatives; explicit sign for changes.
 * - Missing values render as an em dash, never as zero.
 */
export const MINUS = '−'
export const EM_DASH = '—'

type Num = number | null | undefined

function isNum(v: Num): v is number {
  return typeof v === 'number' && Number.isFinite(v)
}

function withMinus(s: string): string {
  return s.replace(/^-/, MINUS)
}

export function formatPercent(v: Num, opts: { dp?: number; signed?: boolean } = {}): string {
  if (!isNum(v)) return EM_DASH
  const dp = opts.dp ?? 1
  const body = (Math.abs(v) * 100).toFixed(dp)
  const isZero = Number(body) === 0
  const sign = v < 0 && !isZero ? MINUS : opts.signed && !isZero ? '+' : ''
  return `${sign}${body}%`
}

export function formatRatio(v: Num, dp = 2): string {
  return isNum(v) ? withMinus(v.toFixed(dp)) : EM_DASH
}

export function formatBasisPoints(v: Num): string {
  if (!isNum(v)) return EM_DASH
  const bp = Math.round(v * 10_000)
  return `${bp > 0 ? '+' : bp < 0 ? MINUS : ''}${Math.abs(bp)} bp`
}

export function formatPrice(v: Num, currency = 'USD'): string {
  if (!isNum(v)) return EM_DASH
  const dp = Math.abs(v) < 1 ? 4 : 2
  return withMinus(
    new Intl.NumberFormat('en-US', {
      style: 'currency',
      currency,
      minimumFractionDigits: dp,
      maximumFractionDigits: dp,
    }).format(v),
  )
}

export function formatCompactCurrency(v: Num, currency = 'USD'): string {
  if (!isNum(v)) return EM_DASH
  return withMinus(
    new Intl.NumberFormat('en-US', {
      style: 'currency',
      currency,
      notation: 'compact',
      maximumFractionDigits: 2,
    }).format(v),
  )
}

export function formatInteger(v: Num): string {
  return isNum(v) ? withMinus(new Intl.NumberFormat('en-US').format(Math.round(v))) : EM_DASH
}

/** ISO-like date for tables: 2026-11-27. */
export function formatIsoDate(value: string | Date | null | undefined): string {
  if (!value) return EM_DASH
  const d = typeof value === 'string' ? new Date(value) : value
  if (Number.isNaN(d.getTime())) return EM_DASH
  return d.toISOString().slice(0, 10)
}

/** Timestamp in the viewer's locale with seconds: 2026-11-30 14:32:05. */
export function formatTimestamp(value: string | null | undefined): string {
  if (!value) return EM_DASH
  const d = new Date(value)
  if (Number.isNaN(d.getTime())) return EM_DASH
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`
}

/** Market events are shown in exchange time: "Mon 09:30 ET". */
export function formatEt(value: string, opts: { weekday?: boolean } = {}): string {
  const d = new Date(value)
  const parts = new Intl.DateTimeFormat('en-US', {
    timeZone: 'America/New_York',
    weekday: opts.weekday ? 'short' : undefined,
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
  }).format(d)
  return `${parts} ET`
}

export function relativeTime(value: string, now: Date = new Date()): string {
  const diff = (new Date(value).getTime() - now.getTime()) / 1000
  const rtf = new Intl.RelativeTimeFormat('en', { numeric: 'auto' })
  const abs = Math.abs(diff)
  if (abs < 60) return rtf.format(Math.round(diff), 'second')
  if (abs < 3600) return rtf.format(Math.round(diff / 60), 'minute')
  if (abs < 86_400) return rtf.format(Math.round(diff / 3600), 'hour')
  return rtf.format(Math.round(diff / 86_400), 'day')
}

export function shortHash(hash: string | null | undefined, n = 10): string {
  return hash ? `${hash.slice(0, n)}…` : EM_DASH
}

const PROVIDER_NAMES: Record<string, string> = { tiingo: 'Tiingo', alpaca: 'Alpaca', fred: 'FRED' }

/** "tiingo+alpaca" (history from the first, recent closes from the second) -> "Tiingo and Alpaca". */
export function providerLabel(p: string | null | undefined): string {
  if (!p) return '—'
  return p
    .split('+')
    .map((x) => PROVIDER_NAMES[x] ?? x.charAt(0).toUpperCase() + x.slice(1))
    .join(' and ')
}

/** Calendar date for reading, e.g. "Dec 2, 2026" (or "Dec 2026" with ``month``). Parsed as a
 * plain date, so a session date never shifts by a day across time zones. */
export function formatDay(value: string | null | undefined, opts: { month?: boolean } = {}): string {
  if (!value) return EM_DASH
  const [y, m, d] = value.slice(0, 10).split('-').map(Number)
  if (!y || !m || !d) return EM_DASH
  const dt = new Date(Date.UTC(y, m - 1, d))
  return dt.toLocaleDateString('en-US', opts.month ? { month: 'short', year: 'numeric', timeZone: 'UTC' } : { month: 'short', day: 'numeric', year: 'numeric', timeZone: 'UTC' })
}
