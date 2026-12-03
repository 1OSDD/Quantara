import { useId, useMemo, useState } from 'react'
import { cn } from '@/lib/cn'
import { formatIsoDate } from '@/lib/format'

export interface LinePoint {
  date: string
  value: number
}

/**
 * Lightweight responsive SVG line chart (temporary visual layer; token-driven colours).
 * Values are plotted as given — no smoothing, no resampling.
 */
export function LineChart({
  points,
  label,
  format,
  height = 220,
  className,
}: {
  points: LinePoint[]
  label: string
  format: (v: number) => string
  height?: number
  className?: string
}) {
  const id = useId()
  const [hover, setHover] = useState<number | null>(null)
  const W = 800
  const H = height
  const pad = { t: 12, r: 8, b: 22, l: 8 }
  const geom = useMemo(() => {
    if (points.length < 2) return null
    const vals = points.map((p) => p.value)
    const min = Math.min(...vals)
    const max = Math.max(...vals)
    const span = max - min || Math.abs(max) || 1
    const x = (i: number) => pad.l + (i / (points.length - 1)) * (W - pad.l - pad.r)
    const y = (v: number) => pad.t + (1 - (v - min) / span) * (H - pad.t - pad.b)
    const d = points.map((p, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${y(p.value).toFixed(1)}`).join('')
    const area = `${d}L${x(points.length - 1).toFixed(1)},${H - pad.b}L${x(0).toFixed(1)},${H - pad.b}Z`
    return { min, max, x, y, d, area }
  }, [points, H, pad.b, pad.l, pad.r, pad.t])

  const first = points[0]
  const last = points[points.length - 1]
  if (!geom || !first || !last) {
    return <p className="py-10 text-center text-dense text-fg-muted">Not enough history to draw a chart.</p>
  }
  const up = last.value >= first.value
  const h = hover === null ? null : points[hover]
  const summary = `${label}: from ${format(first.value)} on ${formatIsoDate(first.date)} to ${format(last.value)} on ${formatIsoDate(last.date)}; low ${format(geom.min)}, high ${format(geom.max)}.`

  return (
    <figure className={cn('relative', className)}>
      <div className="mb-1 flex h-5 items-baseline justify-between gap-3 text-caption text-fg-muted tabular">
        <span>{h ? formatIsoDate(h.date) : `High ${format(geom.max)} · Low ${format(geom.min)}`}</span>
        {h ? <span className="figure text-fg">{format(h.value)}</span> : null}
      </div>
      <svg
        viewBox={`0 0 ${W} ${H}`}
        preserveAspectRatio="none"
        className={cn('block h-auto w-full', up ? 'text-positive' : 'text-negative')}
        style={{ aspectRatio: `${W} / ${H}` }}
        role="img"
        aria-label={summary}
      >
        <defs>
          <linearGradient id={`${id}-fill`} x1="0" x2="0" y1="0" y2="1">
            <stop offset="0%" stopColor="currentColor" stopOpacity="0.14" />
            <stop offset="100%" stopColor="currentColor" stopOpacity="0" />
          </linearGradient>
        </defs>
        <line x1={0} x2={W} y1={H - pad.b} y2={H - pad.b} className="stroke-line" strokeWidth={1} />
        <path d={geom.area} fill={`url(#${id}-fill)`} />
        <path d={geom.d} fill="none" stroke="currentColor" strokeWidth={1.75} vectorEffect="non-scaling-stroke" />
        {/* Pointer-only enhancement; the full description is in the figure's accessible label. */}
        <rect
          x={0}
          y={0}
          width={W}
          height={H}
          fill="transparent"
          onMouseLeave={() => setHover(null)}
          onMouseMove={(e) => {
            const r = e.currentTarget.ownerSVGElement?.getBoundingClientRect()
            if (!r || r.width === 0) return
            const frac = (e.clientX - r.left) / r.width
            setHover(Math.max(0, Math.min(points.length - 1, Math.round(frac * (points.length - 1)))))
          }}
        />
        {hover !== null ? (
          <line
            x1={geom.x(hover)}
            x2={geom.x(hover)}
            y1={pad.t}
            y2={H - pad.b}
            className="stroke-line-strong"
            strokeWidth={1}
            vectorEffect="non-scaling-stroke"
          />
        ) : null}
      </svg>
      <figcaption className="mt-1 flex justify-between text-caption text-fg-subtle tabular">
        <span>{formatIsoDate(first.date)}</span>
        <span>{formatIsoDate(last.date)}</span>
      </figcaption>
    </figure>
  )
}
