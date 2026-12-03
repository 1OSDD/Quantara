import { useEffect, useId, useMemo, useRef, useState, type PointerEvent } from 'react'
import { cn } from '@/lib/cn'
import { formatIsoDate } from '@/lib/format'

export interface PricePointLite {
  date: string
  value: number
}

/** "Nice" axis ticks (1, 2, 2.5, 5 x 10^k) covering [lo, hi]. */
export function niceTicks(lo: number, hi: number, count = 5): number[] {
  if (!Number.isFinite(lo) || !Number.isFinite(hi)) return []
  if (hi === lo) return [lo]
  const raw = (hi - lo) / Math.max(1, count - 1)
  const mag = 10 ** Math.floor(Math.log10(raw))
  const step = ([1, 2, 2.5, 5, 10].find((m) => m * mag >= raw) ?? 10) * mag
  const out: number[] = []
  for (let v = Math.ceil(lo / step) * step; v <= hi + step * 1e-9; v += step) out.push(Number(v.toPrecision(12)))
  return out
}

function dateTicks(points: PricePointLite[], max: number): number[] {
  if (points.length < 2) return []
  const n = Math.min(max, points.length)
  return Array.from({ length: n }, (_, k) => Math.round((k / (n - 1)) * (points.length - 1)))
}

function shortDate(iso: string, spanDays: number): string {
  const d = new Date(`${iso}T00:00:00Z`)
  return spanDays > 400
    ? d.toLocaleDateString(undefined, { month: 'short', year: 'numeric', timeZone: 'UTC' })
    : d.toLocaleDateString(undefined, { month: 'short', day: 'numeric', timeZone: 'UTC' })
}

/**
 * Interactive price chart: real pixel axes (text is never stretched), a crosshair with a value
 * tooltip on hover or touch, and arrow-key stepping for keyboard users. Points are plotted as
 * given, with no smoothing or resampling. Colour follows the change over the range shown, and the
 * change is also stated in text by the caller.
 */
export function PriceChart({
  points,
  label,
  format,
  height = 300,
  className,
}: {
  points: PricePointLite[]
  label: string
  format: (v: number) => string
  height?: number
  className?: string
}) {
  const gid = useId()
  const wrap = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(640)
  const [hover, setHover] = useState<number | null>(null)

  useEffect(() => {
    const el = wrap.current
    if (!el) return
    const ro = new ResizeObserver((entries) => {
      const w = entries[0]?.contentRect.width
      if (w && w > 0) setWidth(Math.round(w))
    })
    ro.observe(el)
    return () => ro.disconnect()
  }, [])

  const compact = width < 480
  const pad = { t: 16, r: compact ? 8 : 12, b: 28, l: compact ? 48 : 64 }
  const geom = useMemo(() => {
    if (points.length < 2) return null
    const vals = points.map((p) => p.value)
    const lo = Math.min(...vals)
    const hi = Math.max(...vals)
    const margin = (hi - lo || Math.abs(hi) || 1) * 0.06
    const ticks = niceTicks(lo - margin, hi + margin, compact ? 4 : 5)
    const y0 = Math.min(lo - margin, ticks[0] ?? lo)
    const y1 = Math.max(hi + margin, ticks[ticks.length - 1] ?? hi)
    const iw = Math.max(1, width - pad.l - pad.r)
    const ih = height - pad.t - pad.b
    const x = (i: number) => pad.l + (i / (points.length - 1)) * iw
    const y = (v: number) => pad.t + (1 - (v - y0) / (y1 - y0)) * ih
    const line = points.map((p, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${y(p.value).toFixed(1)}`).join('')
    const area = `${line}L${x(points.length - 1).toFixed(1)},${pad.t + ih}L${pad.l},${pad.t + ih}Z`
    const days = (Date.parse(points[points.length - 1]!.date) - Date.parse(points[0]!.date)) / 86_400_000
    return { lo, hi, ticks: ticks.filter((t) => t >= y0 && t <= y1), x, y, line, area, ih, days }
  }, [points, width, height, compact, pad.l, pad.r, pad.t, pad.b])

  const first = points[0]
  const last = points[points.length - 1]
  if (!geom || !first || !last) {
    return <p className="py-16 text-center text-dense text-fg-muted">Not enough history to draw a chart.</p>
  }
  const up = last.value >= first.value
  const colour = up ? 'var(--positive)' : 'var(--negative)'
  const h = hover === null ? null : points[hover]
  const change = h ? h.value / first.value - 1 : null
  const summary = `${label}: ${format(first.value)} on ${formatIsoDate(first.date)} to ${format(last.value)} on ${formatIsoDate(last.date)}; low ${format(geom.lo)}, high ${format(geom.hi)}.`

  const pick = (e: PointerEvent<SVGRectElement>) => {
    const r = e.currentTarget.getBoundingClientRect()
    const frac = (e.clientX - r.left) / r.width
    setHover(Math.max(0, Math.min(points.length - 1, Math.round(frac * (points.length - 1)))))
  }
  const hx = hover === null ? 0 : geom.x(hover)
  const tipLeft = hover === null ? 0 : Math.min(Math.max(hx, pad.l + 70), width - pad.r - 70)

  return (
    <figure className={cn('relative select-none', className)}>
      <div ref={wrap} className="relative rounded-md focus-within:ring-2 focus-within:ring-accent">
        {/* Keyboard and screen-reader access: arrow keys step through the closes. */}
        <input
          type="range"
          className="sr-only"
          min={0}
          max={points.length - 1}
          value={hover ?? points.length - 1}
          onChange={(e) => setHover(Number(e.target.value))}
          onBlur={() => setHover(null)}
          aria-label={`${summary} Use the arrow keys to read values.`}
          aria-valuetext={`${formatIsoDate((h ?? last).date)}: ${format((h ?? last).value)}`}
        />
        <svg width={width} height={height} className="block touch-pan-y" aria-hidden>
          <defs>
            <linearGradient id={`${gid}-fill`} x1="0" x2="0" y1="0" y2="1">
              <stop offset="0%" stopColor={colour} stopOpacity="0.16" />
              <stop offset="100%" stopColor={colour} stopOpacity="0" />
            </linearGradient>
          </defs>
          {geom.ticks.map((t) => (
            <g key={t}>
              <line x1={pad.l} x2={width - pad.r} y1={geom.y(t)} y2={geom.y(t)} className="stroke-line" strokeDasharray="2 4" />
              <text x={pad.l - 8} y={geom.y(t)} dy="0.32em" textAnchor="end" className="fill-fg-subtle text-[11px] tabular-nums">
                {format(t)}
              </text>
            </g>
          ))}
          <line x1={pad.l} x2={width - pad.r} y1={pad.t + geom.ih} y2={pad.t + geom.ih} className="stroke-line-strong" />
          {dateTicks(points, compact ? 3 : 6).map((i, k, arr) => (
            <text
              key={i}
              x={geom.x(i)}
              y={height - 8}
              textAnchor={k === 0 ? 'start' : k === arr.length - 1 ? 'end' : 'middle'}
              className="fill-fg-subtle text-[11px]"
            >
              {shortDate(points[i]!.date, geom.days)}
            </text>
          ))}
          <path d={geom.area} fill={`url(#${gid}-fill)`} />
          <path d={geom.line} fill="none" stroke={colour} strokeWidth={2} strokeLinejoin="round" />
          {h && hover !== null ? (
            <g>
              <line x1={hx} x2={hx} y1={pad.t} y2={pad.t + geom.ih} className="stroke-fg-muted" strokeDasharray="3 3" />
              <line x1={pad.l} x2={width - pad.r} y1={geom.y(h.value)} y2={geom.y(h.value)} className="stroke-fg-subtle" strokeDasharray="3 3" />
              <circle cx={hx} cy={geom.y(h.value)} r={4.5} fill={colour} className="stroke-surface" strokeWidth={2} />
            </g>
          ) : null}
          <rect
            x={pad.l}
            y={0}
            width={Math.max(1, width - pad.l - pad.r)}
            height={height}
            fill="transparent"
            onPointerMove={pick}
            onPointerDown={pick}
            onPointerLeave={(e) => {
              if (e.pointerType === 'mouse') setHover(null)
            }}
          />
        </svg>
        {h && hover !== null ? (
          <div
            className="pointer-events-none absolute top-1 z-10 -translate-x-1/2 rounded-lg border border-line bg-surface px-3 py-2 shadow-[var(--shadow-overlay)]"
            style={{ left: tipLeft }}
          >
            <p className="text-caption whitespace-nowrap text-fg-muted">{formatIsoDate(h.date)}</p>
            <p className="font-sans text-body-sm font-semibold whitespace-nowrap text-fg tabular-nums">{format(h.value)}</p>
            {change !== null && hover > 0 ? (
              <p className={cn('text-caption font-medium whitespace-nowrap tabular-nums', change >= 0 ? 'text-positive' : 'text-negative')}>
                {change >= 0 ? '+' : ''}
                {(change * 100).toFixed(2)}% since {formatIsoDate(first.date)}
              </p>
            ) : null}
          </div>
        ) : null}
      </div>
    </figure>
  )
}
