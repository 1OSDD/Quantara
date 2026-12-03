import type { OptimizationView } from '@/lib/domain'
import { formatPercent } from '@/lib/format'

const W = 640
const H = 320
const PAD = { l: 56, r: 24, t: 16, b: 44 }

function ticks(min: number, max: number, count = 5): number[] {
  const step = (max - min) / (count - 1)
  return Array.from({ length: count }, (_, i) => min + i * step)
}

/** Efficient frontier, capital market line (lending segment) and the alternatives (technical view). */
export function FrontierChart({ view }: { view: OptimizationView }) {
  const pts = view.frontier
  const alts = view.alternatives.filter((a) => a.volatility.value != null && a.expected_return.value != null)
  if (pts.length === 0) return null
  const xs = [0, ...pts.map((p) => p.volatility), ...alts.map((a) => a.volatility.value ?? 0)]
  const ys = [...pts.map((p) => p.expected_return), ...alts.map((a) => a.expected_return.value ?? 0)]
  if (view.cml) {
    xs.push(view.cml.end.volatility)
    ys.push(view.cml.start.expected_return, view.cml.end.expected_return)
  }
  const xMax = Math.max(...xs) * 1.05 || 1
  const yMin = Math.min(0, ...ys)
  const yMax = Math.max(...ys) * 1.08 || 1
  const sx = (v: number) => PAD.l + (v / xMax) * (W - PAD.l - PAD.r)
  const sy = (v: number) => H - PAD.b - ((v - yMin) / (yMax - yMin || 1)) * (H - PAD.t - PAD.b)
  const line = pts.map((p, i) => `${i ? 'L' : 'M'}${sx(p.volatility).toFixed(1)},${sy(p.expected_return).toFixed(1)}`).join(' ')

  // Alternatives that land on the same point share one marker and one label.
  const groups = new Map<string, { x: number; y: number; titles: string[]; recommended: boolean }>()
  for (const a of alts) {
    const x = sx(a.volatility.value ?? 0)
    const y = sy(a.expected_return.value ?? 0)
    const key = `${Math.round(x / 4)}:${Math.round(y / 4)}`
    const g = groups.get(key) ?? { x, y, titles: [], recommended: false }
    g.titles.push(a.title)
    g.recommended ||= a.recommended
    groups.set(key, g)
  }
  const desc = `Efficient frontier with ${pts.length} points, from ${formatPercent(pts[0]?.volatility)} to ${formatPercent(
    pts[pts.length - 1]?.volatility,
  )} yearly swing, and ${alts.length} alternatives.`
  return (
    <figure className="m-0 max-w-3xl">
      <svg viewBox={`0 0 ${W} ${H}`} className="h-auto w-full" role="img" aria-label={desc}>
        {ticks(0, xMax).map((t) => (
          <g key={`x${t}`}>
            <line x1={sx(t)} y1={H - PAD.b} x2={sx(t)} y2={H - PAD.b + 4} stroke="var(--line)" />
            <text x={sx(t)} y={H - PAD.b + 16} textAnchor="middle" fontSize="10" fill="var(--text-subtle)">
              {formatPercent(t, { dp: 0 })}
            </text>
          </g>
        ))}
        {ticks(yMin, yMax).map((t) => (
          <g key={`y${t}`}>
            <line x1={PAD.l} y1={sy(t)} x2={W - PAD.r} y2={sy(t)} stroke="var(--line)" strokeOpacity={0.5} />
            <text x={PAD.l - 6} y={sy(t) + 3} textAnchor="end" fontSize="10" fill="var(--text-subtle)">
              {formatPercent(t, { dp: 0 })}
            </text>
          </g>
        ))}
        <text x={(PAD.l + W - PAD.r) / 2} y={H - 6} textAnchor="middle" fontSize="11" fill="var(--text-subtle)">
          Yearly swing (volatility, estimate)
        </text>
        <text x={14} y={H / 2} textAnchor="middle" fontSize="11" fill="var(--text-subtle)" transform={`rotate(-90 14 ${H / 2})`}>
          Expected yearly return (estimate)
        </text>
        {view.cml ? (
          <line
            x1={sx(view.cml.start.volatility)}
            y1={sy(view.cml.start.expected_return)}
            x2={sx(view.cml.end.volatility)}
            y2={sy(view.cml.end.expected_return)}
            stroke="var(--info)"
            strokeDasharray="5 4"
          />
        ) : null}
        <path d={line} fill="none" stroke="var(--accent)" strokeWidth={2} />
        {[...groups.values()].map((g) => {
          const right = g.x > W * 0.65
          return (
            <g key={`${g.x}-${g.y}`}>
              <circle cx={g.x} cy={g.y} r={4} fill={g.recommended ? 'var(--accent)' : 'var(--text-subtle)'} />
              <text
                x={right ? g.x - 7 : g.x + 7}
                y={g.y - 6}
                textAnchor={right ? 'end' : 'start'}
                fontSize="10"
                fill="var(--text-subtle)"
              >
                {g.titles.join(' · ')}
              </text>
            </g>
          )
        })}
      </svg>
      <figcaption className="mt-2 text-caption text-fg-subtle">
        Solid: efficient frontier under your limits. Dashed: capital market line (lending only) to the best
        return-for-risk mix. Under limits the frontier is not the textbook curve.
      </figcaption>
    </figure>
  )
}
