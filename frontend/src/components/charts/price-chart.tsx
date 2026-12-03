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

/** "Aug 21, 2026": the readout's date, in the viewer's locale. */
function longDate(iso: string): string {
  return new Date(`${iso}T00:00:00Z`).toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric', timeZone: 'UTC' })
}

function shortDate(iso: string, spanDays: number): string {
  const d = new Date(`${iso}T00:00:00Z`)
  return spanDays > 400
    ? d.toLocaleDateString(undefined, { month: 'short', year: 'numeric', timeZone: 'UTC' })
    : d.toLocaleDateString(undefined, { month: 'short', day: 'numeric', timeZone: 'UTC' })
}

/**
 * Interactive price chart in the style of a native investing app: the price axis sits on the
 * right edge so the line uses the full width, a readout above the plot states the date, price and
 * change for the point under the finger or cursor (nothing floats over the line), and the start
 * level is marked so a gain or loss reads at a glance. On phones the height follows the width
 * (about 3:5) instead of a fixed desktop height. Points are plotted as given: no smoothing or
 * resampling, and the scale always covers the real low and high.
 *
 * Touch: a horizontal drag scrubs (touch-action pan-y keeps vertical page scrolling native), and
 * the crosshair disappears when the finger lifts. Keyboard: arrow keys step through the closes.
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

  const compact = width < 560
  const plotH = compact ? Math.round(Math.min(height, Math.max(184, width * 0.6))) : height
  const pad = { t: 10, r: compact ? 46 : 60, b: 24, l: 2 }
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
    const ih = plotH - pad.t - pad.b
    const x = (i: number) => pad.l + (i / (points.length - 1)) * iw
    const y = (v: number) => pad.t + (1 - (v - y0) / (y1 - y0)) * ih
    const line = points.map((p, i) => `${i ? 'L' : 'M'}${x(i).toFixed(2)},${y(p.value).toFixed(2)}`).join('')
    const area = `${line}L${x(points.length - 1).toFixed(2)},${pad.t + ih}L${pad.l},${pad.t + ih}Z`
    const days = (Date.parse(points[points.length - 1]!.date) - Date.parse(points[0]!.date)) / 86_400_000
    const shownTicks = ticks.filter((t) => t >= y0 && t <= y1)
    const whole = shownTicks.every((t) => Number.isInteger(t))
    return { lo, hi, ticks: shownTicks, whole, x, y, line, area, ih, iw, days }
  }, [points, width, plotH, compact, pad.l, pad.r, pad.t, pad.b])

  const first = points[0]
  const last = points[points.length - 1]
  if (!geom || !first || !last) {
    return <p className="py-16 text-center text-dense text-fg-muted">Not enough history to draw a chart.</p>
  }
  const up = last.value >= first.value
  const colour = up ? 'var(--positive)' : 'var(--negative)'
  const h = hover === null ? null : points[hover]
  const shown = h ?? last
  const change = shown.value / first.value - 1
  const summary = `${label}: ${format(first.value)} on ${formatIsoDate(first.date)} to ${format(last.value)} on ${formatIsoDate(last.date)}; low ${format(geom.lo)}, high ${format(geom.hi)}.`

  const pick = (e: PointerEvent<SVGRectElement>) => {
    const r = e.currentTarget.getBoundingClientRect()
    const frac = (e.clientX - r.left) / r.width
    setHover(Math.max(0, Math.min(points.length - 1, Math.round(frac * (points.length - 1)))))
  }
  const release = (e: PointerEvent<SVGRectElement>) => {
    if (e.pointerType !== 'mouse') setHover(null)
  }
  const hx = hover === null ? 0 : geom.x(hover)
  const baseY = geom.y(first.value)

  return (
    <figure className={cn('relative select-none', className)}>
      {/* Readout: the point under the finger or cursor, else the latest close. Fixed height, so
          nothing jumps while scrubbing. */}
      <div className="flex min-h-11 items-end justify-between gap-3 px-1 pb-2" aria-hidden>
        <div className="min-w-0">
          <p className="text-caption text-fg-muted">{h ? longDate(h.date) : `Close, ${longDate(last.date)}`}</p>
          <p className="font-sans text-[1.0625rem] leading-tight font-semibold text-fg tabular-nums">{format(shown.value)}</p>
        </div>
        <p className={cn('shrink-0 text-dense font-semibold tabular-nums', change >= 0 ? 'text-positive' : 'text-negative')}>
          {change >= 0 ? '+' : ''}
          {(change * 100).toFixed(2)}%
          <span className="ml-1 font-normal text-fg-muted">since {shortDate(first.date, geom.days)}</span>
        </p>
      </div>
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
          aria-valuetext={`${formatIsoDate(shown.date)}: ${format(shown.value)}`}
        />
        <svg width={width} height={plotH} className="block touch-pan-y" aria-hidden shapeRendering="geometricPrecision">
          <defs>
            <linearGradient id={`${gid}-fill`} x1="0" x2="0" y1="0" y2="1">
              <stop offset="0%" stopColor={colour} stopOpacity="0.14" />
              <stop offset="100%" stopColor={colour} stopOpacity="0" />
            </linearGradient>
          </defs>
          {geom.ticks.map((t) => (
            <g key={t}>
              <line x1={pad.l} x2={pad.l + geom.iw} y1={geom.y(t)} y2={geom.y(t)} className="stroke-line" strokeOpacity={0.7} strokeWidth={1} />
              <text x={width - 2} y={geom.y(t)} dy="0.32em" textAnchor="end" className="fill-fg-subtle text-[10.5px] tabular-nums">
                {geom.whole ? format(t).replace(/[.,]00(?=\D*$)/, '') : format(t)}
              </text>
            </g>
          ))}
          {/* Start level: above it the range gained, below it lost. */}
          <line x1={pad.l} x2={pad.l + geom.iw} y1={baseY} y2={baseY} className="stroke-fg-subtle" strokeOpacity={0.55} strokeDasharray="1 3" strokeLinecap="round" />
          {dateTicks(points, compact ? 3 : 6).map((i, k, arr) => (
            <text
              key={i}
              x={geom.x(i)}
              y={plotH - 6}
              textAnchor={k === 0 ? 'start' : k === arr.length - 1 ? 'end' : 'middle'}
              className="fill-fg-subtle text-[10.5px]"
            >
              {shortDate(points[i]!.date, geom.days)}
            </text>
          ))}
          <path d={geom.area} fill={`url(#${gid}-fill)`} />
          <path d={geom.line} fill="none" stroke={colour} strokeWidth={1.75} strokeLinejoin="round" strokeLinecap="round" />
          {h && hover !== null ? (
            <g>
              <line x1={hx} x2={hx} y1={pad.t} y2={pad.t + geom.ih} className="stroke-fg-muted" strokeWidth={1} />
              <circle cx={hx} cy={geom.y(h.value)} r={4.5} fill={colour} className="stroke-surface" strokeWidth={2} />
            </g>
          ) : (
            <circle cx={geom.x(points.length - 1)} cy={geom.y(last.value)} r={3} fill={colour} />
          )}
          <rect
            x={pad.l}
            y={0}
            width={geom.iw}
            height={plotH}
            fill="transparent"
            onPointerMove={pick}
            onPointerDown={pick}
            onPointerUp={release}
            onPointerCancel={release}
            onPointerLeave={(e) => {
              if (e.pointerType === 'mouse') setHover(null)
            }}
          />
        </svg>
      </div>
    </figure>
  )
}
