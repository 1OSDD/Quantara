import { ArrowRight, Check } from 'lucide-react'
import { useState } from 'react'
import { ASSET_CLASS, AssetLogo } from '@/components/market/market-bits'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/cn'
import type { Alternative, OptimizationView } from '@/lib/domain'
import { formatPercent } from '@/lib/format'

const EPS = 0.0005

function num(v: unknown): number | null {
  return typeof v === 'number' && Number.isFinite(v) ? v : null
}

/** Plain trade-off sentence from the engine's own numbers (wording only compares). */
export function tradeoff(cur: Alternative | undefined, alt: Alternative): string {
  const rv = num(alt.volatility.value)
  const rr = num(alt.expected_return.value)
  const cv = num(cur?.volatility.value)
  const cr = num(cur?.expected_return.value)
  if (rv === null || rr === null || cv === null || cr === null) return alt.text
  if (rv < cv - EPS && rr < cr - EPS) return 'A smoother ride, paid for with a lower estimated return.'
  if (rv < cv - EPS) return 'A smoother ride without giving up estimated return.'
  if (rr > cr + EPS && rv > cv + EPS) return 'More estimated return, with bigger ups and downs.'
  if (rr > cr + EPS) return 'More estimated return for a similar ride.'
  return 'A similar ride, rearranged to fit your limits.'
}

function Delta({
  label,
  help,
  before,
  after,
  goodWhen,
  signed,
  dp = 1,
  isRatio,
}: {
  label: string
  help: string
  before: number | null
  after: number | null
  goodWhen: 'up' | 'down'
  signed?: boolean
  dp?: number
  isRatio?: boolean
}) {
  const fmt = (v: number | null) => (v === null ? '—' : isRatio ? v.toFixed(2) : formatPercent(v, { dp, signed }))
  const d = before !== null && after !== null ? after - before : null
  const tol = isRatio ? 0.005 : EPS
  const better = d !== null && Math.abs(d) >= tol ? (goodWhen === 'up' ? d > 0 : d < 0) : null
  return (
    <div className="rounded-xl border border-line bg-surface p-4">
      <p className="text-dense font-medium text-fg">{label}</p>
      <p className="text-caption text-fg-subtle">{help}</p>
      <div className="mt-3 flex items-end gap-3">
        <div>
          <p className="text-caption text-fg-muted">Now</p>
          <p className="font-sans text-body font-medium text-fg-muted tabular-nums">{fmt(before)}</p>
        </div>
        <ArrowRight aria-hidden className="mb-1.5 size-4 text-fg-subtle" />
        <div>
          <p className="text-caption text-fg-muted">After</p>
          <p className="font-sans text-[1.5rem] leading-none font-semibold text-fg tabular-nums">{fmt(after)}</p>
        </div>
        {better !== null ? (
          <span
            className={cn(
              'mb-0.5 ml-auto rounded-md px-1.5 py-0.5 text-caption font-semibold',
              better ? 'bg-positive-weak text-positive' : 'bg-warning-weak text-warning',
            )}
          >
            {better ? 'Better' : 'Trade-off'}
          </span>
        ) : (
          <span className="mb-0.5 ml-auto rounded-md bg-surface-2 px-1.5 py-0.5 text-caption font-medium text-fg-muted">Similar</span>
        )}
      </div>
    </div>
  )
}

/** Two stacked bars (now / after) by holding, coloured by asset class. */
function MixBars({ alt }: { alt: Alternative }) {
  const rows = alt.weights
  const bar = (key: 'current' | 'weight', label: string) => (
    <div className="flex items-center gap-3">
      <span className="w-12 shrink-0 text-caption font-medium text-fg-muted">{label}</span>
      <span className="sr-only">
        {`${label}: ${rows.filter((r) => r[key] > 0).map((r) => `${r.symbol} ${formatPercent(r[key], { dp: 0 })}`).join(', ')}`}
      </span>
      <div aria-hidden className="flex h-4 min-w-0 flex-1 overflow-hidden rounded-full bg-surface-2">
        {rows
          .filter((r) => r[key] > 0)
          .map((r, i) => (
            <span
              key={r.symbol}
              title={`${r.symbol} ${formatPercent(r[key], { dp: 1 })}`}
              className={cn('h-full border-r-2 border-surface last:border-r-0', ASSET_CLASS[r.asset_class]?.bg ?? 'bg-ac-equity', i % 2 ? 'opacity-75' : '')}
              style={{ width: `${r[key] * 100}%` }}
            />
          ))}
      </div>
    </div>
  )
  return (
    <div className="space-y-2">
      {bar('current', 'Now')}
      {bar('weight', 'After')}
    </div>
  )
}

function ChangeTable({ alt }: { alt: Alternative }) {
  const rows = [...alt.weights].sort((a, b) => Math.abs(b.change) - Math.abs(a.change))
  return (
    <ul className="divide-y divide-line" aria-label={`${alt.title}: changes by holding`}>
      {rows.map((w) => {
        const same = Math.abs(w.change) < EPS
        const verb = same ? 'No change' : w.current === 0 ? 'Add' : w.weight === 0 ? 'Sell all' : w.change > 0 ? 'Buy more' : 'Reduce'
        return (
          <li key={w.symbol} className="grid grid-cols-[auto_minmax(0,1fr)_auto] items-center gap-x-3 gap-y-1 py-2.5 sm:grid-cols-[auto_minmax(0,1fr)_9rem_6rem]">
            <AssetLogo item={{ symbol: w.symbol, name: w.name, type: w.type, asset_class: w.asset_class, sector: w.sector }} size="sm" />
            <span className="min-w-0">
              <span className="figure block text-dense font-semibold text-fg">{w.symbol}</span>
              <span className="block truncate text-caption text-fg-muted">{w.name}</span>
            </span>
            <span className="col-start-2 flex items-center gap-1.5 text-dense tabular-nums sm:col-start-3">
              <span className="text-fg-muted">{formatPercent(w.current, { dp: 1 })}</span>
              <ArrowRight aria-hidden className="size-3 text-fg-subtle" />
              <span className="font-semibold text-fg">{formatPercent(w.weight, { dp: 1 })}</span>
            </span>
            <span
              className={cn(
                'row-start-1 col-start-3 justify-self-end rounded-md px-1.5 py-0.5 text-caption font-semibold whitespace-nowrap sm:row-start-auto sm:col-start-4',
                same ? 'text-fg-subtle' : w.change > 0 ? 'bg-positive-weak text-positive' : 'bg-negative-weak text-negative',
              )}
            >
              {same ? verb : `${verb} ${formatPercent(Math.abs(w.change), { dp: 1 })}`}
            </span>
          </li>
        )
      })}
    </ul>
  )
}

/**
 * Before → after comparison of the investor's current mix with one alternative at a time. The
 * suggested alternative is shown first; the other strategies stay one tab away. Every figure is
 * the optimisation engine's result; choosing a mix only prepares a proposal for approval.
 */
export function MixComparison({
  view,
  onUse,
  busy,
}: {
  view: OptimizationView
  onUse: (alt: Alternative) => void
  busy: boolean
}) {
  const cur = view.alternatives.find((a) => a.key === 'current')
  const options = view.alternatives
    .filter((a) => a.key !== 'current')
    .sort((a, b) => Number(b.recommended) - Number(a.recommended))
  const [key, setKey] = useState(options[0]?.key ?? '')
  const alt = options.find((a) => a.key === key) ?? options[0]
  if (!alt) return null
  const ok = alt.status === 'OPTIMAL'
  const moves = alt.weights.filter((w) => Math.abs(w.change) >= EPS).length

  return (
    <section aria-labelledby="compare-title" className="overflow-hidden rounded-[var(--radius-panel)] border border-line bg-surface shadow-sm">
      <div className="border-b border-line px-4 pt-4 sm:px-6">
        <h2 id="compare-title" className="text-body font-semibold text-fg">
          Your portfolio now vs. an alternative
        </h2>
        <div role="tablist" aria-label="Alternatives" className="-mx-1 mt-3 flex gap-1 overflow-x-auto pb-px">
          {options.map((o) => (
            <button
              key={o.key}
              role="tab"
              type="button"
              aria-selected={o.key === alt.key}
              onClick={() => setKey(o.key)}
              className={cn(
                'flex h-10 shrink-0 items-center gap-1.5 border-b-2 px-3 text-dense font-medium whitespace-nowrap transition-colors',
                o.key === alt.key ? 'border-accent text-fg' : 'border-transparent text-fg-muted hover:text-fg',
                o.status !== 'OPTIMAL' && 'opacity-60',
              )}
            >
              {o.title}
              {o.recommended ? <span className="rounded bg-accent-weak px-1.5 py-px text-caption font-semibold text-accent">Suggested</span> : null}
            </button>
          ))}
        </div>
      </div>

      {!ok ? (
        <p className="px-6 py-6 text-dense text-fg-muted">{alt.reason ?? 'This option could not be built within your limits.'}</p>
      ) : (
        <div role="tabpanel" className="space-y-6 px-4 py-5 sm:px-6">
          <div>
            <p className="text-[1.25rem] leading-snug font-semibold text-fg">{tradeoff(cur, alt)}</p>
            <p className="mt-1 text-dense text-fg-muted">{alt.text}</p>
          </div>
          <div className="grid gap-3 md:grid-cols-3">
            <Delta
              label="Expected yearly return"
              help="Estimate from past prices, not a promise"
              before={num(cur?.expected_return.value)}
              after={num(alt.expected_return.value)}
              goodWhen="up"
              signed
            />
            <Delta
              label="Typical yearly swing"
              help="How bumpy the ride has been (volatility)"
              before={num(cur?.volatility.value)}
              after={num(alt.volatility.value)}
              goodWhen="down"
            />
            <Delta
              label="Return per unit of risk"
              help="Sharpe ratio; higher is more efficient"
              before={num(cur?.sharpe.value)}
              after={num(alt.sharpe.value)}
              goodWhen="up"
              isRatio
            />
          </div>
          <div className="space-y-4">
            <div>
              <h3 className="text-dense font-semibold text-fg">How the mix changes</h3>
              <p className="mb-3 text-caption text-fg-muted">
                {moves} holding{moves === 1 ? '' : 's'} change
                {typeof alt.turnover === 'number' ? `; about ${formatPercent(alt.turnover, { dp: 0 })} of the money moves` : ''}.
              </p>
              <MixBars alt={alt} />
              <ul className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-caption text-fg-muted">
                {[...new Set(alt.weights.map((w) => w.asset_class))].map((c) => (
                  <li key={c} className="flex items-center gap-1.5">
                    <span aria-hidden className={cn('size-2.5 rounded-sm', ASSET_CLASS[c]?.bg ?? 'bg-ac-equity')} />
                    {ASSET_CLASS[c]?.label ?? c}
                  </li>
                ))}
              </ul>
            </div>
            <ChangeTable alt={alt} />
          </div>
          <div className="flex flex-col gap-3 rounded-xl bg-surface-2 px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
            <p className="text-dense text-fg-muted">
              Choosing this prepares a proposal. <strong className="font-medium text-fg">Nothing changes until you approve it</strong>, and
              Quantara never places trades.
            </p>
            <Button variant="primary" disabled={busy} onClick={() => onUse(alt)} className="shrink-0">
              <Check aria-hidden /> Review this change
            </Button>
          </div>
        </div>
      )}
    </section>
  )
}
