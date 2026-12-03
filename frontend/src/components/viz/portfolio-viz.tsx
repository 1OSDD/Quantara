import { useId, useMemo, useState, type PointerEvent } from 'react'
import { AssetLogo } from '@/components/market/market-bits'
import { cn } from '@/lib/cn'
import { formatDay, formatPercent } from '@/lib/format'

/* Portfolio visualisations for the investor pages. They only draw values the engines returned
 * (weights, volatility, the growth series); scaling to pixels is the only arithmetic here. */

export interface RibbonHolding {
  symbol: string
  name: string
  asset_class: string
  weight: number
  type?: string
}

const CLASS_VAR: Record<string, string> = {
  equity: 'var(--ac-equity)',
  bond: 'var(--ac-bond)',
  commodity: 'var(--ac-commodity)',
  real_estate: 'var(--ac-real-estate)',
  crypto: 'var(--ac-crypto)',
  cash: 'var(--ac-cash)',
}
const SHADES = [1, 0.74, 0.52, 0.36]

/** Colour for each holding: its asset-class hue, stepped lighter for further holdings of that class. */
export function holdingColors(holdings: RibbonHolding[]): Map<string, { color: string; opacity: number }> {
  const seen = new Map<string, number>()
  const out = new Map<string, { color: string; opacity: number }>()
  for (const h of [...holdings].sort((a, b) => b.weight - a.weight)) {
    const n = seen.get(h.asset_class) ?? 0
    seen.set(h.asset_class, n + 1)
    out.set(h.symbol, { color: CLASS_VAR[h.asset_class] ?? 'var(--text-subtle)', opacity: SHADES[Math.min(n, SHADES.length - 1)]! })
  }
  return out
}

/** One continuous bar of the whole portfolio; hovering a share highlights its row and back. */
export function AllocationRibbon({
  holdings,
  className,
  legend = true,
  labels = true,
  height = 'h-11',
}: {
  holdings: RibbonHolding[]
  className?: string
  legend?: boolean
  /** Percentages inside the wider segments (off for thin ribbons). */
  labels?: boolean
  height?: string
}) {
  const [hot, setHot] = useState<string | null>(null)
  const sorted = [...holdings].sort((a, b) => b.weight - a.weight)
  const colors = holdingColors(holdings)
  const summary = sorted.map((h) => `${h.symbol} ${formatPercent(h.weight, { dp: 0 })}`).join(', ')
  return (
    <div className={className}>
      <p className="sr-only">Allocation: {summary}</p>
      <div aria-hidden className={cn('flex w-full gap-[3px] overflow-hidden rounded-[6px]', height)}>
        {sorted.map((h) => {
          const c = colors.get(h.symbol)!
          return (
            <span
              key={h.symbol}
              onPointerEnter={() => setHot(h.symbol)}
              onPointerLeave={() => setHot(null)}
              className="relative h-full min-w-[3px] transition-[flex-grow,opacity] duration-500 ease-[var(--ease-out)]"
              style={{
                flexGrow: h.weight,
                flexBasis: 0,
                // Shade the fill, not the element, so the label inside keeps full contrast.
                background: `color-mix(in oklab, ${c.color} ${Math.round(c.opacity * 100)}%, var(--bg))`,
                opacity: hot && hot !== h.symbol ? 0.25 : 1,
              }}
            >
              {labels && h.weight >= 0.12 ? (
                <span
                  className={cn(
                    'figure absolute inset-y-0 left-2.5 flex items-center text-caption font-semibold text-white [text-shadow:0_1px_1px_rgb(0_0_0/0.25)]',
                    // Dark theme: class hues are light, but faded shades over the dark canvas are not.
                    c.opacity >= 0.7 ? 'dark:text-frame dark:[text-shadow:none]' : 'dark:text-frame-fg',
                  )}
                >
                  {formatPercent(h.weight, { dp: 0 })}
                </span>
              ) : null}
            </span>
          )
        })}
      </div>
      {legend ? (
        <ul className="mt-4 grid gap-x-8 gap-y-1 sm:grid-cols-2">
          {sorted.map((h) => {
            const c = colors.get(h.symbol)!
            return (
              <li
                key={h.symbol}
                onPointerEnter={() => setHot(h.symbol)}
                onPointerLeave={() => setHot(null)}
                className={cn(
                  'flex items-center gap-3 rounded-md py-1.5 transition-opacity',
                  hot && hot !== h.symbol && 'opacity-45',
                )}
              >
                <span aria-hidden className="h-6 w-1 shrink-0 rounded-full" style={{ background: c.color, opacity: c.opacity }} />
                <AssetLogo item={h} size="sm" />
                <span className="min-w-0 flex-1 leading-tight">
                  <span className="block truncate text-body-sm font-medium text-fg">{h.name}</span>
                  <span className="figure block text-caption text-fg-subtle">{h.symbol}</span>
                </span>
                <span className="figure text-body-sm font-semibold text-fg">{formatPercent(h.weight, { dp: 0 })}</span>
              </li>
            )
          })}
        </ul>
      ) : null}
    </div>
  )
}

/** Where the portfolio's typical yearly swing sits against the investor's own limit. */
export function RiskBearing({
  volatility,
  limit,
  profileLabel,
  className,
}: {
  volatility: number
  limit: number | null
  profileLabel: string
  className?: string
}) {
  const top = Math.max(0.3, Math.ceil((Math.max(volatility, limit ?? 0) * 1.25) / 0.1) * 0.1)
  const pos = (v: number) => `${Math.min(100, (v / top) * 100)}%`
  const over = limit !== null && volatility > limit
  const ticks = Array.from({ length: Math.round(top / 0.1) + 1 }, (_, i) => i * 0.1)
  return (
    <div className={className}>
      <div className="flex items-baseline justify-between gap-3">
        <p className="text-dense text-fg-muted">Typical yearly swing</p>
        <p className={cn('figure font-display text-[2.6rem] leading-none', over ? 'text-negative' : 'text-fg')}>
          {formatPercent(volatility, { dp: 0 })}
        </p>
      </div>
      <p className="sr-only">
        Typical yearly swing {formatPercent(volatility, { dp: 1 })}
        {limit !== null ? `; limit for a ${profileLabel} investor ${formatPercent(limit, { dp: 0 })}` : ''}
      </p>
      <div className="relative mt-4 h-9" aria-hidden>
        <div className="absolute inset-x-0 top-3.5 h-2 rounded-full bg-surface-2" />
        {limit !== null ? (
          <div className="absolute top-3.5 left-0 h-2 rounded-l-full bg-positive/25" style={{ width: pos(limit) }} />
        ) : null}
        {limit !== null ? (
          <div className="absolute top-1.5 h-6 w-px bg-fg-muted" style={{ left: pos(limit) }}>
            <span className="figure absolute top-7 -translate-x-1/2 text-caption whitespace-nowrap text-fg-muted">
              {profileLabel} limit {formatPercent(limit, { dp: 0 })}
            </span>
          </div>
        ) : null}
        <div
          className="absolute top-0 -translate-x-1/2 transition-[left] duration-700 ease-[var(--ease-out)]"
          style={{ left: pos(volatility) }}
        >
          <svg width="18" height="36" viewBox="0 0 18 36" aria-hidden>
            <path d="M9 2 15 11 9 20 3 11Z" className={over ? 'fill-negative' : 'fill-accent'} />
            <path d="M9 20v14" className={over ? 'stroke-negative' : 'stroke-accent'} strokeWidth="1.5" />
          </svg>
        </div>
      </div>
      <div className="figure mt-6 flex justify-between text-caption text-fg-subtle" aria-hidden>
        {ticks.map((t) => (
          <span key={t}>{formatPercent(t, { dp: 0 })}</span>
        ))}
      </div>
    </div>
  )
}

export interface GrowthPointLite {
  date: string
  value: number
}

/** Interactive growth line: the change from the first point, with a crosshair readout. */
export function GrowthArea({
  points,
  className,
  height = 180,
  label,
}: {
  points: GrowthPointLite[]
  className?: string
  height?: number
  label: string
}) {
  const gid = useId()
  const [i, setI] = useState<number | null>(null)
  const W = 640
  const H = height
  const geo = useMemo(() => {
    if (points.length < 2) return null
    const base = points[0]!.value
    const rel = points.map((p) => p.value / base - 1)
    const lo = Math.min(0, ...rel)
    const hi = Math.max(0, ...rel)
    const span = hi - lo || 1
    const y = (v: number) => 8 + (1 - (v - lo) / span) * (H - 16)
    const x = (k: number) => (k / (points.length - 1)) * W
    const d = rel.map((v, k) => `${k ? 'L' : 'M'}${x(k).toFixed(1)},${y(v).toFixed(1)}`).join(' ')
    return { rel, y, x, d, zero: y(0) }
  }, [points, H])
  if (!geo) return null
  const last = geo.rel[geo.rel.length - 1] ?? 0
  const up = last >= 0
  const stroke = up ? 'var(--positive)' : 'var(--negative)'
  const onMove = (e: PointerEvent<SVGSVGElement>) => {
    const r = e.currentTarget.getBoundingClientRect()
    const k = Math.round(((e.clientX - r.left) / r.width) * (points.length - 1))
    setI(Math.max(0, Math.min(points.length - 1, k)))
  }
  const shown = i ?? points.length - 1
  const v = geo.rel[shown] ?? 0
  return (
    <figure className={className}>
      <figcaption className="flex items-baseline justify-between gap-3">
        <span className="text-dense text-fg-muted">{label}</span>
        <span className="figure text-dense">
          <span className={cn('font-semibold', v >= 0 ? 'text-positive' : 'text-negative')}>
            {formatPercent(v, { dp: 1, signed: true })}
          </span>
          <span className="ml-2 text-fg-subtle">{formatDay(points[shown]!.date)}</span>
        </span>
      </figcaption>
      <div className="relative mt-2">
      {/* Fixed height, stretched only horizontally; the marker is HTML so it stays round. */}
      <svg
        viewBox={`0 0 ${W} ${H}`}
        preserveAspectRatio="none"
        className="block w-full touch-pan-y overflow-visible"
        style={{ height: H }}
        onPointerMove={onMove}
        onPointerLeave={() => setI(null)}
        role="img"
        aria-label={`${label}: ${formatPercent(last, { dp: 1, signed: true })} from ${formatDay(points[0]!.date)} to ${formatDay(points[points.length - 1]!.date)}`}
      >
        <defs>
          <linearGradient id={gid} x1="0" x2="0" y1="0" y2="1">
            <stop offset="0%" stopColor={stroke} stopOpacity="0.16" />
            <stop offset="100%" stopColor={stroke} stopOpacity="0" />
          </linearGradient>
        </defs>
        <line x1="0" x2={W} y1={geo.zero} y2={geo.zero} stroke="var(--border-strong)" strokeDasharray="2 4" strokeWidth="1" vectorEffect="non-scaling-stroke" />
        <path d={`${geo.d} L${W},${geo.zero} L0,${geo.zero} Z`} fill={`url(#${gid})`} />
        <path d={geo.d} fill="none" stroke={stroke} strokeWidth="1.75" vectorEffect="non-scaling-stroke" strokeLinejoin="round" />
        {i !== null ? (
          <>
            <line x1={geo.x(i)} x2={geo.x(i)} y1="0" y2={H} stroke="var(--text-subtle)" strokeWidth="1" vectorEffect="non-scaling-stroke" />
          </>
        ) : null}
      </svg>
      {i !== null ? (
        <span
          aria-hidden
          className="pointer-events-none absolute size-2.5 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 bg-surface"
          style={{ left: `${(geo.x(i) / W) * 100}%`, top: geo.y(v), borderColor: stroke }}
        />
      ) : null}
      </div>
    </figure>
  )
}
