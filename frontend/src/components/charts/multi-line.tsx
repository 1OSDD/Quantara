import { useId, useMemo, useState } from 'react'
import { cn } from '@/lib/cn'
import { formatIsoDate } from '@/lib/format'

const pad = { t: 14, r: 12, b: 24, l: 44 }

export interface Series {
  key: string
  label: string
  points: Array<[string, number]>
  color: string
  dashed?: boolean
  emphasis?: boolean
}

/**
 * Several growth paths on one SVG chart (value of 1 invested). Values are plotted as given.
 * The hover readout lists every series at the hovered date; colour is never the only cue
 * (the legend repeats labels and line styles).
 */
export function MultiLineChart({
  series,
  label,
  format,
  height = 260,
  className,
}: {
  series: Series[]
  label: string
  format: (v: number) => string
  height?: number
  className?: string
}) {
  const id = useId()
  const [hover, setHover] = useState<number | null>(null)
  const W = 800
  const H = height
  const base = series[0]?.points ?? []
  const geom = useMemo(() => {
    const first = series[0]?.points ?? []
    const all = series.flatMap((s) => s.points.map((p) => p[1]))
    if (first.length < 2 || all.length === 0) return null
    const min = Math.min(...all)
    const max = Math.max(...all)
    const span = max - min || 1
    const n = first.length
    const x = (i: number) => pad.l + (i / (n - 1)) * (W - pad.l - pad.r)
    const y = (v: number) => pad.t + (1 - (v - min) / span) * (H - pad.t - pad.b)
    const ticks = [min, min + span / 2, max]
    const paths = series.map((s) => s.points.map((p, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${y(p[1]).toFixed(1)}`).join(''))
    const years: Array<{ i: number; label: string }> = []
    let prev = ''
    first.forEach((p, i) => {
      const yr = p[0].slice(0, 4)
      if (yr !== prev) {
        if (prev) years.push({ i, label: yr })
        prev = yr
      }
    })
    return { x, y, ticks, paths, years }
  }, [series, H, W])

  if (!geom) return <p className="text-dense text-fg-muted">Not enough history to draw this chart.</p>
  const hi = hover === null ? null : Math.min(hover, base.length - 1)
  return (
    <figure className={cn('min-w-0', className)} aria-labelledby={`${id}-cap`}>
      <figcaption id={`${id}-cap`} className="sr-only">
        {label}
      </figcaption>
      <div className="relative">
        <svg
          viewBox={`0 0 ${W} ${H}`}
          className="h-auto w-full touch-pan-y"
          role="img"
          aria-label={label}
          onPointerMove={(e) => {
            const r = e.currentTarget.getBoundingClientRect()
            const rel = ((e.clientX - r.left) / r.width) * W
            setHover(Math.round(((rel - pad.l) / (W - pad.l - pad.r)) * (base.length - 1)))
          }}
          onPointerLeave={() => setHover(null)}
          // Touch: scrub while the finger is down; vertical swipes still scroll the page (pan-y).
          onPointerUp={(e) => {
            if (e.pointerType !== 'mouse') setHover(null)
          }}
          onPointerCancel={() => setHover(null)}
        >
          {geom.ticks.map((t) => (
            <g key={t}>
              <line x1={pad.l} x2={W - pad.r} y1={geom.y(t)} y2={geom.y(t)} stroke="var(--rule)" strokeOpacity={0.8} strokeWidth="1" />
              <text x={pad.l - 6} y={geom.y(t) + 4} textAnchor="end" className="fill-fg-subtle figure text-[11px]">
                {format(t)}
              </text>
            </g>
          ))}
          {geom.years.map((yr) => (
            <text key={yr.label} x={geom.x(yr.i)} y={H - 6} textAnchor="middle" className="fill-fg-subtle figure text-[11px]">
              {yr.label}
            </text>
          ))}
          {series.map((s, k) => (
            <path
              key={s.key}
              d={geom.paths[k]}
              fill="none"
              stroke={s.color}
              strokeWidth={s.emphasis ? 2.4 : 1.4}
              strokeDasharray={s.dashed ? '5 4' : undefined}
              vectorEffect="non-scaling-stroke"
            />
          ))}
          {hi !== null && hi >= 0 ? (
            <line x1={geom.x(hi)} x2={geom.x(hi)} y1={pad.t} y2={H - pad.b} stroke="var(--border-strong)" strokeWidth="1" />
          ) : null}
        </svg>
        {hi !== null && hi >= 0 ? (
          <div className="pointer-events-none absolute top-2 left-14 rounded-lg border border-line bg-surface/95 px-3 py-2 text-caption shadow-[var(--shadow-overlay)]">
            <p className="figure mb-1 text-fg-subtle">{formatIsoDate(base[hi]?.[0])}</p>
            {series.map((s) => (
              <p key={s.key} className="flex justify-between gap-4">
                <span className="text-fg-muted">{s.label}</span>
                <span className="figure text-fg">{s.points[hi] ? format(s.points[hi][1]) : '—'}</span>
              </p>
            ))}
          </div>
        ) : null}
      </div>
      <ul className="mt-3 flex flex-wrap gap-x-5 gap-y-1.5 text-dense text-fg-muted">
        {series.map((s) => (
          <li key={s.key} className="flex items-center gap-2">
            <svg width="22" height="6" aria-hidden>
              <line x1="0" x2="22" y1="3" y2="3" stroke={s.color} strokeWidth={s.emphasis ? 3 : 2} strokeDasharray={s.dashed ? '4 3' : undefined} />
            </svg>
            {s.label}
          </li>
        ))}
      </ul>
    </figure>
  )
}
