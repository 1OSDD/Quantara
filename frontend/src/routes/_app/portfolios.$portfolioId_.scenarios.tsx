import { useQuery } from '@tanstack/react-query'
import { Link, createFileRoute } from '@tanstack/react-router'
import { ChevronDown, CloudLightning, History, LineChart as LineIcon } from 'lucide-react'
import { useState } from 'react'
import { MultiLineChart, type Series } from '@/components/charts/multi-line'
import { formatMetricValue } from '@/components/data/metric'
import { EmptyState, ErrorState, PageHeader } from '@/components/states/states'
import { Button } from '@/components/ui/button'
import { Panel, Skeleton } from '@/components/ui/primitives'
import { cn } from '@/lib/cn'
import {
  backtestQuery,
  historyEpisodesQuery,
  portfolioQuery,
  presetsQuery,
  useShock,
  type HistoryView,
  type Rebalance,
  type ShockView,
} from '@/lib/domain'
import { formatPercent } from '@/lib/format'
import type { Metric as MetricT } from '@/lib/metric'

export const Route = createFileRoute('/_app/portfolios/$portfolioId_/scenarios')({
  component: ScenariosPage,
})

const m = (x: MetricT | null | undefined, signed = true) => (x ? formatMetricValue(x, { signed }) : '—')

function Kind({ tone, children }: { tone: 'hypo' | 'hist'; children: string }) {
  return (
    <span
      className={cn(
        'inline-flex rounded-md px-2 py-0.5 text-[0.6875rem] font-bold tracking-[0.1em] uppercase',
        tone === 'hypo' ? 'bg-accent-weak text-accent' : 'bg-surface-2 text-fg-muted',
      )}
    >
      {children}
    </span>
  )
}

function Assumptions({ items }: { items: string[] }) {
  if (items.length === 0) return null
  return (
    <details className="group mt-4 rounded-lg border border-line px-4 py-2 text-dense text-fg-muted">
      <summary className="flex cursor-pointer list-none items-center gap-2 py-1 text-fg">
        <ChevronDown aria-hidden className="size-4 transition-transform group-open:rotate-180" />
        How this was worked out
      </summary>
      <ul className="mt-1 list-disc space-y-1 pb-2 pl-5">
        {items.map((a) => (
          <li key={a}>{a}</li>
        ))}
      </ul>
    </details>
  )
}

/* ── Hypothetical what-ifs ───────────────────────────────────────────────────────────────── */

function ShockResult({ v }: { v: ShockView }) {
  if (!v.available) return <p className="text-body-sm text-fg-muted">{v.unavailable_reason}</p>
  const rows = [...(v.rows ?? [])].sort((a, b) => (a.contribution.value ?? 0) - (b.contribution.value ?? 0))
  return (
    <div>
      <div className="grid gap-6 sm:grid-cols-[auto_1fr] sm:items-end">
        <div>
          <p className="text-caption text-fg-subtle">Your portfolio over about {v.horizon_days} trading days</p>
          <p
            className={cn(
              'figure text-[2.75rem] font-semibold leading-none tracking-tight',
              (v.portfolio?.value ?? 0) < 0 ? 'text-negative' : 'text-fg',
            )}
          >
            {m(v.portfolio)}
          </p>
        </div>
        <p className="text-body-sm text-fg-muted sm:pb-1">
          Likely range <span className="figure text-fg">{m(v.low)}</span> to{' '}
          <span className="figure text-fg">{m(v.high)}</span>. {v.text}
        </p>
      </div>
      <table className="mt-5 w-full text-body-sm">
        <caption className="sr-only">Effect on each holding</caption>
        <thead>
          <tr className="text-left text-caption text-fg-subtle">
            <th className="py-1.5 font-medium">Holding</th>
            <th className="py-1.5 text-right font-medium">Share</th>
            <th className="py-1.5 text-right font-medium">Likely change</th>
            <th className="hidden py-1.5 text-right font-medium sm:table-cell">Range</th>
            <th className="py-1.5 text-right font-medium">Effect on you</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-line border-t border-line">
          {rows.map((r) => (
            <tr key={r.symbol}>
              <td className="py-2 pr-2">
                <span className="figure text-dense font-medium">{r.symbol}</span>{' '}
                <span className="text-fg-muted">{r.name}</span>
                {r.shocked ? <span className="ml-2 text-caption text-accent">assumed</span> : null}
              </td>
              <td className="figure py-2 text-right">{formatPercent(r.weight, { dp: 0 })}</td>
              <td className="figure py-2 text-right">{m(r.change)}</td>
              <td className="figure hidden py-2 text-right text-fg-muted sm:table-cell">
                {r.shocked ? '—' : `${m(r.low)} to ${m(r.high)}`}
              </td>
              <td className="figure py-2 text-right font-semibold">{m(r.contribution)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <Assumptions items={v.assumptions ?? []} />
    </div>
  )
}

function WhatIf({ portfolioId }: { portfolioId: string }) {
  const presets = useQuery(presetsQuery)
  const shock = useShock(portfolioId)
  const [chosen, setChosen] = useState<string | null>(null)
  const run = (key: string) => {
    setChosen(key)
    shock.mutate({ preset: key })
  }
  return (
    <Panel className="p-5 sm:p-6">
      <div className="flex flex-wrap items-center gap-3">
        <Kind tone="hypo">Hypothetical</Kind>
        <h2 className="section-title">What if…</h2>
      </div>
      <p className="mt-2 max-w-2xl text-body-sm text-fg-muted">
        Pick a market move. Quantara works out how your other holdings tend to move with it, using how they behaved
        together over the past three years. This is a what-if, not a prediction.
      </p>
      <fieldset className="mt-4 flex flex-wrap gap-2">
        <legend className="sr-only">Market moves</legend>
        {presets.isPending ? <Skeleton className="h-9 w-80" /> : null}
        {(presets.data ?? []).map((p) => (
          <button
            key={p.key}
            type="button"
            aria-pressed={chosen === p.key}
            onClick={() => run(p.key)}
            className={cn(
              'rounded-full border px-3.5 py-1.5 text-dense transition-colors',
              chosen === p.key
                ? 'border-accent bg-accent text-accent-fg'
                : 'border-line bg-surface text-fg hover:border-accent hover:text-accent',
            )}
          >
            {p.title}
          </button>
        ))}
      </fieldset>
      <div className="mt-6 border-t border-rule pt-5" aria-live="polite">
        {shock.isPending ? <Skeleton className="h-40 w-full" /> : null}
        {shock.isError ? <ErrorState error={shock.error} title="The what-if could not be worked out" /> : null}
        {shock.data && !shock.isPending ? <ShockResult v={shock.data} /> : null}
        {!shock.data && !shock.isPending && !shock.isError ? (
          <p className="text-body-sm text-fg-subtle">Choose a move above to see its effect.</p>
        ) : null}
      </div>
    </Panel>
  )
}

/* ── Historical episodes ─────────────────────────────────────────────────────────────────── */

type Ep = NonNullable<HistoryView['episodes']>[number]

function Episode({ e }: { e: Ep }) {
  const path = (e.path ?? []) as Array<[string, number]>
  let d = ''
  if (path.length > 1) {
    const vals = path.map((p) => p[1])
    const lo = Math.min(...vals)
    const hi = Math.max(...vals)
    const span = hi - lo || 1
    d = path.map((p, i) => `${i ? 'L' : 'M'}${((i / (path.length - 1)) * 120).toFixed(1)},${(4 + (1 - (p[1] - lo) / span) * 32).toFixed(1)}`).join('')
  }
  return (
    <li className="grid gap-3 py-4 sm:grid-cols-[1fr_8rem_7rem_7rem] sm:items-center">
      <div className="min-w-0">
        <p className="text-[0.9375rem] text-fg">{e.title}</p>
        <p className="figure text-caption text-fg-subtle">
          {e.start} to {e.end}
        </p>
        {!e.available ? <p className="mt-1 text-dense text-fg-muted">{e.unavailable_reason}</p> : null}
      </div>
      {e.available ? (
        <>
          <svg viewBox="0 0 120 40" className="h-10 w-32" aria-hidden>
            <path d={d} fill="none" stroke="var(--accent)" strokeWidth="1.5" vectorEffect="non-scaling-stroke" />
          </svg>
          <p className="text-right">
            <span className="block text-caption text-fg-subtle">Whole period</span>
            <span className="figure text-fg">{m(e.total_return)}</span>
          </p>
          <p className="text-right">
            <span className="block text-caption text-fg-subtle">Worst fall</span>
            <span className="figure text-negative">{m(e.max_drawdown, false)}</span>
          </p>
        </>
      ) : null}
    </li>
  )
}

function PastStress({ portfolioId }: { portfolioId: string }) {
  const q = useQuery(historyEpisodesQuery(portfolioId))
  return (
    <Panel className="p-5 sm:p-6">
      <div className="flex flex-wrap items-center gap-3">
        <Kind tone="hist">Historical</Kind>
        <h2 className="section-title">Past market stress</h2>
      </div>
      <p className="mt-2 max-w-2xl text-body-sm text-fg-muted">
        How today’s mix would have done through real market falls, held without changes. Only shown when Quantara has
        prices for every holding in that period.
      </p>
      {q.isPending ? <Skeleton className="mt-4 h-40 w-full" /> : null}
      {q.isError ? <ErrorState error={q.error} title="Past periods could not be loaded" /> : null}
      {q.data ? (
        <>
          <ul className="mt-2 divide-y divide-line">
            {(q.data.episodes ?? []).map((e) => (
              <Episode key={e.key} e={e as unknown as Ep} />
            ))}
          </ul>
          <Assumptions items={q.data.assumptions ?? []} />
        </>
      ) : null}
    </Panel>
  )
}

/* ── Backtest ────────────────────────────────────────────────────────────────────────────── */

const COLORS: Record<string, Pick<Series, 'color' | 'dashed' | 'emphasis'>> = {
  yours: { color: 'var(--accent)', emphasis: true },
  yours_hold: { color: 'var(--accent)', dashed: true },
  equal: { color: '#A89B78' },
  min_var: { color: 'var(--info)', dashed: true },
  even_risk: { color: 'var(--text)' },
  hrp: { color: 'var(--warning)', dashed: true },
}

function Backtest({ portfolioId }: { portfolioId: string }) {
  const [rebalance, setRebalance] = useState<Rebalance>('monthly')
  const q = useQuery(backtestQuery(portfolioId, rebalance, 5))
  const v = q.data
  const series: Series[] =
    (v?.strategies ?? []).map((s) => ({ key: s.key, label: s.title, points: s.curve as Array<[string, number]>, ...(COLORS[s.key] ?? { color: 'var(--text-muted)' }) })) ?? []
  return (
    <Panel className="p-5 sm:p-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-3">
          <Kind tone="hist">Historical simulation</Kind>
          <h2 className="section-title">How it would have done</h2>
        </div>
        <label className="flex items-center gap-2 text-dense text-fg-muted">
          Rebalance
          <select
            value={rebalance}
            onChange={(e) => setRebalance(e.target.value as Rebalance)}
            className="h-8 rounded-full border border-line bg-surface px-3 text-dense text-fg"
          >
            <option value="monthly">Monthly</option>
            <option value="quarterly">Quarterly</option>
            <option value="never">Never</option>
          </select>
        </label>
      </div>
      <p className="mt-2 max-w-2xl text-body-sm text-fg-muted">
        Your mix compared with simple alternatives, replayed on real past prices with trading costs. Each alternative
        only uses information available at the time. Past results do not predict future ones.
      </p>
      {q.isPending ? <Skeleton className="mt-4 h-72 w-full" /> : null}
      {q.isError ? <ErrorState error={q.error} title="The past-performance test could not run" /> : null}
      {v && !v.available ? <p className="mt-4 text-body-sm text-fg-muted">{v.unavailable_reason}</p> : null}
      {v?.available ? (
        <div className={cn('mt-5', q.isFetching && 'opacity-60')}>
          <MultiLineChart
            series={series}
            label={`Value of 1 dollar invested, ${v.start} to ${v.end}`}
            format={(x) => formatPercent(x - 1, { dp: 0, signed: true })}
          />
          <div className="mt-5 overflow-x-auto">
            <table className="w-full min-w-[34rem] text-body-sm">
              <caption className="sr-only">Results by approach</caption>
              <thead>
                <tr className="text-left text-caption text-fg-subtle">
                  <th className="py-1.5 font-medium">Approach</th>
                  <th className="py-1.5 text-right font-medium">Yearly return</th>
                  <th className="py-1.5 text-right font-medium">Typical swing</th>
                  <th className="py-1.5 text-right font-medium">Worst fall</th>
                  <th className="py-1.5 text-right font-medium">Return per unit of risk</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line border-t border-line">
                {(v.strategies ?? []).map((s) => (
                  <tr key={s.key} className={s.key === 'yours' ? 'font-semibold' : undefined}>
                    <td className="py-2 pr-2">
                      <span className="block">{s.title}</span>
                      <span className="block text-caption font-normal text-fg-subtle">{s.text}</span>
                    </td>
                    <td className="figure py-2 text-right">{m(s.cagr)}</td>
                    <td className="figure py-2 text-right">{m(s.volatility, false)}</td>
                    <td className="figure py-2 text-right">{m(s.max_drawdown, false)}</td>
                    <td className="figure py-2 text-right">{m(s.sharpe, false)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="mt-3 text-caption text-fg-subtle">
            {v.start} to {v.end} · trading cost {v.cost_bps} basis points per trade · each approach re-estimated from the
            previous {v.estimation_window} days of prices.
          </p>
          <Assumptions items={v.assumptions ?? []} />
        </div>
      ) : null}
    </Panel>
  )
}

function ScenariosPage() {
  const { portfolioId } = Route.useParams()
  const p = useQuery(portfolioQuery(portfolioId))
  if (p.isError) return <ErrorState error={p.error} title="This portfolio could not be loaded" />
  const empty = p.data && p.data.holdings.length === 0
  return (
    <>
      <PageHeader
        eyebrow={
          <span>
            <Link to="/portfolios" className="hover:text-accent">
              Portfolios
            </Link>{' '}
            /{' '}
            <Link to="/portfolios/$portfolioId" params={{ portfolioId }} className="hover:text-accent">
              {p.data?.name ?? '…'}
            </Link>
          </span>
        }
        title="What-ifs and history"
        description="Three different questions, kept apart: a hypothetical move, what really happened in past market stress, and a replay of different approaches."
        actions={
          <Button variant="secondary" asChild>
            <Link to="/advisor" search={{ portfolio: portfolioId }}>
              Ask the advisor
            </Link>
          </Button>
        }
      />
      {empty ? (
        <Panel>
          <EmptyState icon={CloudLightning} title="Add holdings first" art="storm">
            What-ifs need at least one holding.
          </EmptyState>
        </Panel>
      ) : (
        <div className="space-y-6">
          <WhatIf portfolioId={portfolioId} />
          <PastStress portfolioId={portfolioId} />
          <Backtest portfolioId={portfolioId} />
          <p className="flex items-center gap-2 text-dense text-fg-subtle">
            <History aria-hidden className="size-4" /> Historical sections use real stored prices.
            <LineIcon aria-hidden className="ml-2 size-4" /> Hypothetical sections are illustrations, not forecasts.
          </p>
        </div>
      )}
    </>
  )
}
