import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { ArrowRight } from 'lucide-react'
import type { ReactNode } from 'react'
import { MultiLineChart } from '@/components/charts/multi-line'
import { formatMetricValue } from '@/components/data/metric'
import { AllocationDonut, SEGMENT } from '@/components/investor/allocation'
import { SeverityChip } from '@/components/investor/portfolio-summary'
import { AssetLogo } from '@/components/market/market-bits'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/cn'
import { portfolioQuery } from '@/lib/domain'
import { formatPercent } from '@/lib/format'
import type { Metric as MetricT } from '@/lib/metric'

/**
 * Renders the structured blocks an advisor answer carries. Blocks are produced only by Quantara's
 * tools (backend/src/quantara/copilot/tools.py) from engine results; the model cannot create or
 * change them, and nothing here is computed from the model's text. Charts draw the given values
 * only (no smoothing or extrapolation). See docs/ADVISOR_AUDIT.md §13 for the block contracts.
 */
type Num = number | null | undefined
type Block = Record<string, unknown> & { type: string }

const pct = (v: Num, signed = false, dp = 1) => formatPercent(v ?? null, { dp, signed })
const isNum = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v)

function Card({
  title,
  aside,
  children,
  className,
  footer,
}: {
  title?: ReactNode
  aside?: ReactNode
  children: ReactNode
  className?: string
  footer?: ReactNode
}) {
  return (
    <section className={cn('mt-3 overflow-hidden rounded-xl border border-line bg-surface shadow-[0_1px_2px_rgba(16,24,40,0.04)]', className)}>
      {title ? (
        <header className="flex items-baseline justify-between gap-3 border-b border-line px-4 py-2.5">
          <h3 className="min-w-0 text-dense font-semibold text-fg">{title}</h3>
          {aside ? <span className="shrink-0 text-caption text-fg-subtle">{aside}</span> : null}
        </header>
      ) : null}
      <div className="px-4 py-3">{children}</div>
      {footer ? <footer className="border-t border-line bg-surface-2/50 px-4 py-2.5 text-caption text-fg-muted">{footer}</footer> : null}
    </section>
  )
}

/** Horizontal bars around a zero line: losses to the left, gains to the right. Values are shown as text too. */
function DivergingBars({
  rows,
  label,
}: {
  rows: Array<{ key: string; label: ReactNode; sub?: string; value: number | null; text: string }>
  label: string
}) {
  const max = Math.max(1e-9, ...rows.map((r) => Math.abs(r.value ?? 0)))
  return (
    <ul aria-label={label} className="space-y-2">
      {rows.map((r) => {
        const v = r.value ?? 0
        const w = `${(Math.abs(v) / max) * 50}%`
        return (
          <li key={r.key} className="grid grid-cols-[minmax(0,7.5rem)_minmax(0,1fr)_4rem] items-center gap-3 text-dense sm:grid-cols-[minmax(0,10rem)_minmax(0,1fr)_4.5rem]">
            <span className="min-w-0">
              <span className="flex items-center gap-1.5 truncate font-medium text-fg">{r.label}</span>
              {r.sub ? <span className="block text-caption leading-snug text-fg-subtle">{r.sub}</span> : null}
            </span>
            <span aria-hidden className="relative h-2.5 rounded-full bg-surface-2">
              <span className="absolute inset-y-[-3px] left-1/2 w-px bg-line-strong" />
              {r.value !== null ? (
                <span
                  className={cn('absolute inset-y-0 rounded-full', v < 0 ? 'bg-negative' : 'bg-positive')}
                  style={v < 0 ? { right: '50%', width: w } : { left: '50%', width: w }}
                />
              ) : null}
            </span>
            <span className={cn('figure text-right font-medium', r.value === null ? 'text-fg-subtle' : v < 0 ? 'text-negative' : 'text-positive')}>{r.text}</span>
          </li>
        )
      })}
    </ul>
  )
}

function Stat({ label, value, tone, hint }: { label: string; value: string; tone?: 'neg' | 'pos'; hint?: string }) {
  return (
    <div className="min-w-0 rounded-lg bg-surface-2/60 px-3 py-2.5">
      <p className="truncate text-caption text-fg-muted">{label}</p>
      <p className={cn('figure mt-0.5 text-[1.125rem] leading-tight font-semibold', tone === 'neg' ? 'text-negative' : tone === 'pos' ? 'text-positive' : 'text-fg')}>{value}</p>
      {hint ? <p className="mt-0.5 truncate text-caption text-fg-subtle">{hint}</p> : null}
    </div>
  )
}

function metricTone(m: MetricT, signed: boolean): 'neg' | 'pos' | undefined {
  if (!signed || m.value === null) return undefined
  return m.value < 0 ? 'neg' : m.value > 0 ? 'pos' : undefined
}

/* ── Blocks ─────────────────────────────────────────────────────────────────────────────────── */

function MetricsBlock({ b }: { b: Block }) {
  const rows = (b.rows as Array<{ label: string; metric: MetricT; kind?: string }>) ?? []
  const link = b.link as { symbol?: string } | undefined
  const asOf = rows.find((r) => r.metric.as_of)?.metric.as_of
  return (
    <Card
      title={
        link?.symbol ? (
          <span className="flex items-center gap-2">
            <AssetLogo item={{ symbol: link.symbol, name: link.symbol }} size="xs" />
            {b.title as string}
          </span>
        ) : (
          (b.title as string)
        )
      }
      aside={asOf ? `as of ${asOf}` : undefined}
      footer={
        link?.symbol ? (
          <Link to="/markets/asset" search={{ symbol: link.symbol }} className="font-medium text-accent hover:underline">
            Open {link.symbol} details
          </Link>
        ) : undefined
      }
    >
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        {rows.map((r) => (
          <Stat
            key={r.label}
            label={r.label}
            value={r.metric.value === null ? 'Not available' : formatMetricValue(r.metric, { signed: r.kind === 'signed' })}
            tone={metricTone(r.metric, r.kind === 'signed')}
          />
        ))}
      </div>
    </Card>
  )
}

function HoldingsBlock({ b }: { b: Block }) {
  const items = (b.items as Array<{ symbol: string; name?: string; asset_class?: string; weight: number }>) ?? []
  const pid = (b.portfolio_id as string | undefined) ?? ''
  // Asset class (for the logo fallback) comes from the same portfolio's record; weights come from the tool.
  const p = useQuery({ ...portfolioQuery(pid), enabled: !!pid })
  const cls = new Map((p.data?.holdings ?? []).map((h) => [h.symbol, h.asset_class]))
  return (
    <Card title={`${b.title as string} · current mix`} aside={`${items.length} holdings`}>
      <AllocationDonut
        label={`${b.title as string}: weight of each holding`}
        centre={String(items.length)}
        centreLabel="holdings"
        items={items.map((h) => ({
          key: h.symbol,
          label: h.symbol,
          sub: h.name,
          weight: h.weight,
          icon: <AssetLogo item={{ symbol: h.symbol, name: h.name ?? h.symbol, asset_class: h.asset_class ?? cls.get(h.symbol) ?? 'equity' }} size="xs" />,
        }))}
      />
    </Card>
  )
}

function FindingsBlock({ b }: { b: Block }) {
  const items = (b.items as Array<{ severity: string; title: string; explanation: string; advice?: string }>) ?? []
  const count = (s: string) => items.filter((i) => i.severity === s).length
  const summary = [count('high') ? `${count('high')} high` : '', count('medium') ? `${count('medium')} medium` : '', count('low') ? `${count('low')} low` : '']
    .filter(Boolean)
    .join(' · ')
  return (
    <Card
      title={`Risk checks · ${b.profile as string} profile`}
      aside={`${b.checks_run as number} checks run${summary ? ` · ${summary}` : ''}`}
      footer={
        b.portfolio_id ? (
          <span>
            Limits are Quantara policy assumptions, not rules of law.{' '}
            <Link to="/portfolios/$portfolioId" params={{ portfolioId: b.portfolio_id as string }} className="font-medium text-accent underline underline-offset-2 hover:no-underline">
              See the full risk review
            </Link>
          </span>
        ) : undefined
      }
    >
      {items.length === 0 ? (
        <p className="text-body-sm text-fg-muted">None of the checks found a problem. That does not mean the portfolio cannot lose value.</p>
      ) : (
        <ul className="divide-y divide-line">
          {items.map((f) => (
            <li key={f.title} className="flex gap-3 py-2.5 first:pt-0 last:pb-0">
              <span
                aria-hidden
                className={cn('mt-1.5 size-2 shrink-0 rounded-full', f.severity === 'high' ? 'bg-negative' : f.severity === 'medium' ? 'bg-warning' : 'bg-fg-subtle')}
              />
              <div className="min-w-0 flex-1">
                <p className="flex flex-wrap items-center gap-2 text-body-sm font-semibold text-fg">
                  {f.title}
                  <SeverityChip severity={f.severity} />
                </p>
                <p className="mt-0.5 text-dense text-fg-muted">{f.explanation}</p>
                {f.advice ? <p className="mt-1 text-dense text-fg">{f.advice}</p> : null}
              </div>
            </li>
          ))}
        </ul>
      )}
    </Card>
  )
}

interface AltItem {
  key: string
  title: string
  status: string
  recommended: boolean
  expected_yearly_return_estimate: Num
  typical_yearly_swing_estimate: Num
  share_moved: Num
  weights: Array<{ symbol: string; weight: number; change: number }>
}

function MixStrip({ label, parts }: { label: string; parts: Array<{ symbol: string; w: number }> }) {
  return (
    <div className="flex items-center gap-3">
      <span className="w-16 shrink-0 text-caption font-medium text-fg-muted">{label}</span>
      <span className="sr-only">{`${label}: ${parts.map((p) => `${p.symbol} ${pct(p.w, false, 0)}`).join(', ')}`}</span>
      <div aria-hidden className="flex h-3.5 min-w-0 flex-1 overflow-hidden rounded-full bg-surface-2">
        {parts.map((p, i) => (
          <span key={p.symbol} title={`${p.symbol} ${pct(p.w)}`} className="h-full border-r border-surface last:border-r-0" style={{ width: `${p.w * 100}%`, background: SEGMENT[i % SEGMENT.length] }} />
        ))}
      </div>
    </div>
  )
}

function AlternativesBlock({ b }: { b: Block }) {
  const all = (b.items as AltItem[]) ?? []
  const items = all.filter((a) => a.status === 'OPTIMAL' && a.key !== 'current')
  const cur = all.find((a) => a.key === 'current')
  const best = items.find((a) => a.recommended) ?? items[0]
  if (!best) return <Card title="Alternatives">{(b.conflict as string) ?? 'No alternative fits your limits.'}</Card>
  const symbols = best.weights.map((w) => w.symbol)
  const now = symbols.map((s) => {
    const w = best.weights.find((x) => x.symbol === s)
    return { symbol: s, w: Math.max(0, (w?.weight ?? 0) - (w?.change ?? 0)) }
  })
  const after = best.weights.map((w) => ({ symbol: w.symbol, w: Math.max(0, w.weight) }))
  const moves = [...best.weights].filter((w) => Math.abs(w.change) > 0.0005).sort((a, b2) => Math.abs(b2.change) - Math.abs(a.change))
  const cmp = (label: string, before: Num, afterV: Num, signed: boolean) => (
    <div className="min-w-0 rounded-lg bg-surface-2/60 px-3 py-2.5">
      <p className="truncate text-caption text-fg-muted">{label}</p>
      <p className="mt-0.5 flex items-baseline gap-1.5">
        <span className="figure text-dense text-fg-muted">{pct(before, signed)}</span>
        <ArrowRight aria-hidden className="size-3 self-center text-fg-subtle" />
        <span className="figure text-[1.125rem] font-semibold text-fg">{pct(afterV, signed)}</span>
      </p>
    </div>
  )
  return (
    <Card
      title={`Suggested mix · ${best.title}`}
      aside={isNum(best.share_moved) ? `${pct(best.share_moved, false, 0)} of the money moves` : undefined}
      footer={
        <span className="flex flex-wrap items-center justify-between gap-2">
          <span>Estimates from past prices, not promises. Nothing changes until you approve.</span>
          <Button size="sm" variant="primary" asChild>
            <Link to="/portfolios/$portfolioId/improve" params={{ portfolioId: b.portfolio_id as string }}>
              Review this change
            </Link>
          </Button>
        </span>
      }
    >
      <div className="grid grid-cols-2 gap-2">
        {cmp('Typical yearly swing (estimate)', cur?.typical_yearly_swing_estimate, best.typical_yearly_swing_estimate, false)}
        {cmp('Yearly return (estimate)', cur?.expected_yearly_return_estimate, best.expected_yearly_return_estimate, true)}
      </div>
      <div className="mt-4 space-y-2">
        <MixStrip label="Now" parts={now.filter((p) => p.w > 0)} />
        <MixStrip label="Suggested" parts={after.filter((p) => p.w > 0)} />
      </div>
      {moves.length ? (
        <ul className="mt-4 divide-y divide-line">
          {moves.slice(0, 6).map((w) => {
            const before = w.weight - w.change
            const verb = before <= 0.0005 ? 'Add' : w.weight <= 0.0005 ? 'Sell all' : w.change > 0 ? 'Buy more' : 'Reduce'
            return (
              <li key={w.symbol} className="flex items-center gap-2.5 py-2 text-dense">
                <AssetLogo item={{ symbol: w.symbol, name: w.symbol }} size="xs" />
                <span className="figure w-16 shrink-0 font-semibold text-fg">{w.symbol}</span>
                <span className="figure flex flex-1 items-center gap-1 text-fg-muted">
                  {pct(before)} <ArrowRight aria-hidden className="size-3" /> <span className="font-semibold text-fg">{pct(w.weight)}</span>
                </span>
                <span className={cn('rounded-md px-1.5 py-0.5 text-caption font-semibold whitespace-nowrap', w.change > 0 ? 'bg-positive-weak text-positive' : 'bg-negative-weak text-negative')}>
                  {verb} {pct(Math.abs(w.change))}
                </span>
              </li>
            )
          })}
          {moves.length > 6 ? <li className="py-2 text-caption text-fg-subtle">and {moves.length - 6} smaller changes</li> : null}
        </ul>
      ) : null}
    </Card>
  )
}

function ScenarioBlock({ b }: { b: Block }) {
  const v = b.view as {
    title: string
    available: boolean
    unavailable_reason?: string | null
    shocks?: Record<string, number>
    portfolio?: MetricT | null
    low?: MetricT | null
    high?: MetricT | null
    horizon_days?: number | null
    rows?: Array<{ symbol: string; name: string; weight: number; shocked: boolean; change: MetricT; contribution: MetricT }>
  }
  if (!v.available) return <Card title="What-if">{v.unavailable_reason}</Card>
  const est = v.portfolio?.value ?? null
  const lo = v.low?.value ?? null
  const hi = v.high?.value ?? null
  const rows = [...(v.rows ?? [])]
    .filter((r) => r.contribution.value !== null)
    .sort((a, c) => Math.abs(c.contribution.value ?? 0) - Math.abs(a.contribution.value ?? 0))
    .slice(0, 6)
  const shockText = Object.entries(v.shocks ?? {})
    .map(([s, x]) => `${s} ${pct(x, true, 0)}`)
    .join(', ')
  // Range strip: domain spans the range and zero.
  const dLo = Math.min(lo ?? 0, est ?? 0, 0)
  const dHi = Math.max(hi ?? 0, est ?? 0, 0)
  const span = dHi - dLo || 1
  const pos = (x: number) => `${((x - dLo) / span) * 100}%`
  return (
    <Card
      title={`What-if · ${v.title}`}
      aside={shockText ? `Assumed move: ${shockText}` : undefined}
      footer={
        <span>
          Hypothetical, based on how your holdings moved together in the past; not a prediction. Real crises can be worse.{' '}
          <Link to="/portfolios/$portfolioId/scenarios" params={{ portfolioId: b.portfolio_id as string }} className="font-medium text-accent underline underline-offset-2 hover:no-underline">
            Explore what-ifs
          </Link>
        </span>
      }
    >
      <div className="flex flex-wrap items-end gap-x-6 gap-y-2">
        <div>
          <p className="text-caption text-fg-muted">Estimated change for your portfolio</p>
          <p className={cn('figure text-[1.875rem] leading-none font-semibold', (est ?? 0) < 0 ? 'text-negative' : 'text-fg')}>
            {v.portfolio ? formatMetricValue(v.portfolio, { signed: true }) : '—'}
          </p>
        </div>
        <p className="text-dense text-fg-muted">
          Likely range <span className="figure font-medium text-fg">{v.low ? formatMetricValue(v.low, { signed: true }) : '—'}</span> to{' '}
          <span className="figure font-medium text-fg">{v.high ? formatMetricValue(v.high, { signed: true }) : '—'}</span>
        </p>
      </div>
      {lo !== null && hi !== null && est !== null ? (
        <div aria-hidden className="relative mt-4 mb-1 h-2 rounded-full bg-surface-2">
          <span className="absolute inset-y-0 rounded-full bg-negative/25" style={{ left: pos(lo), width: `calc(${pos(hi)} - ${pos(lo)})` }} />
          <span className="absolute inset-y-[-4px] w-px bg-line-strong" style={{ left: pos(0) }} />
          <span className="absolute top-1/2 size-3 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-surface bg-negative" style={{ left: pos(est) }} />
        </div>
      ) : null}
      {rows.length ? (
        <div className="mt-4">
          <p className="mb-2 text-caption font-medium text-fg-muted">Biggest effects on your portfolio (contribution)</p>
          <DivergingBars
            label="Contribution of each holding to the estimated change"
            rows={rows.map((r) => ({
              key: r.symbol,
              label: (
                <>
                  <AssetLogo item={{ symbol: r.symbol, name: r.name }} size="xs" />
                  {r.symbol}
                </>
              ),
              sub: `${pct(r.weight, false, 0)} held · moves ${r.change.value === null ? 'n/a' : pct(r.change.value, true)}`,
              value: r.contribution.value,
              text: formatMetricValue(r.contribution, { signed: true }),
            }))}
          />
        </div>
      ) : null}
    </Card>
  )
}

function HistoryBlock({ b }: { b: Block }) {
  const items = (b.items as Array<{ title: string; period: string; available: boolean; reason?: string; total_return: Num; largest_fall: Num }>) ?? []
  const ok = items.filter((e) => e.available && isNum(e.total_return))
  const missing = items.filter((e) => !e.available)
  return (
    <Card
      title="Past market stress · your current mix"
      aside="actual past prices"
      footer={missing.length ? `No price history for: ${missing.map((e) => e.title).join(', ')}.` : 'Past results do not predict future ones.'}
    >
      {ok.length ? (
        <DivergingBars
          label="Total return in each past period"
          rows={ok.map((e) => ({
            key: e.title,
            label: e.title,
            sub: `${e.period}${isNum(e.largest_fall) ? ` · worst fall ${pct(e.largest_fall)}` : ''}`,
            value: e.total_return ?? null,
            text: pct(e.total_return, true),
          }))}
        />
      ) : (
        <p className="text-body-sm text-fg-muted">Quantara doesn’t have prices far enough back for these periods.</p>
      )}
    </Card>
  )
}

function BacktestBlock({ b }: { b: Block }) {
  const items = (b.items as Array<{ key: string; title: string; total_return: Num; yearly_return?: Num; typical_yearly_swing: Num; largest_fall: Num }>) ?? []
  const curves = (b.curves as Array<{ title: string; points: Array<[string, number]> }>) ?? []
  return (
    <Card title="Past-performance test" aside={b.period as string} footer="Historical simulation with trading costs. Past results do not predict future ones.">
      {(curves[0]?.points.length ?? 0) > 1 ? (
        <MultiLineChart
          height={200}
          label={`Value of 1 dollar invested, ${b.period as string}`}
          format={(x) => formatPercent(x - 1, { dp: 0, signed: true })}
          series={curves.map((c, i) => ({ key: c.title, label: c.title, points: c.points, color: SEGMENT[i % SEGMENT.length] ?? 'var(--seg-1)', emphasis: i === 0, dashed: i > 0 }))}
        />
      ) : null}
      <div className="mt-3 overflow-x-auto">
        <table className="w-full min-w-[26rem] text-dense">
          <thead>
            <tr className="text-left text-caption text-fg-subtle">
              <th className="py-1 font-medium">Approach</th>
              <th className="py-1 text-right font-medium">Total</th>
              <th className="py-1 text-right font-medium">Per year</th>
              <th className="py-1 text-right font-medium">Swing</th>
              <th className="py-1 text-right font-medium">Worst fall</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {items.map((s) => (
              <tr key={s.key}>
                <td className="py-1.5 pr-2 text-fg">{s.title}</td>
                <td className="figure py-1.5 text-right">{pct(s.total_return, true)}</td>
                <td className="figure py-1.5 text-right">{pct(s.yearly_return, true)}</td>
                <td className="figure py-1.5 text-right">{pct(s.typical_yearly_swing)}</td>
                <td className="figure py-1.5 text-right">{pct(s.largest_fall)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  )
}

function InstrumentsBlock({ b }: { b: Block }) {
  const items = (b.items as Array<{ symbol: string; name: string; kind: string; return_1y: Num; has_prices: boolean }>) ?? []
  return (
    <Card title="Matching investments">
      <ul className="-my-1 divide-y divide-line">
        {items.map((i) => (
          <li key={i.symbol}>
            <Link to="/markets/asset" search={{ symbol: i.symbol }} className="flex items-center gap-2.5 py-2 text-dense hover:text-accent">
              <AssetLogo item={{ symbol: i.symbol, name: i.name }} size="xs" />
              <span className="min-w-0 flex-1 truncate">
                <span className="figure mr-2 font-semibold">{i.symbol}</span>
                <span className="text-fg-muted">{i.name}</span>
              </span>
              <span className={cn('figure shrink-0', !i.has_prices ? 'text-fg-subtle' : (i.return_1y ?? 0) < 0 ? 'text-negative' : 'text-positive')}>
                {i.has_prices ? `${pct(i.return_1y, true)} 1y` : 'No prices yet'}
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </Card>
  )
}

function ComparisonBlock({ b }: { b: Block }) {
  const items = (b.items as Array<{ symbol: string; name: string; return_1y: Num; volatility_1y: Num; max_drawdown_1y: Num }>) ?? []
  const corr = b.correlation as number | null
  const measures = [
    ['Past-year return', 'return_1y', true],
    ['Typical yearly swing', 'volatility_1y', false],
    ['Largest fall (1 year)', 'max_drawdown_1y', false],
  ] as const
  return (
    <Card
      title="Side by side · past year"
      footer={
        corr !== null && corr !== undefined ? (
          <span>
            Over the past year they moved together {corr > 0.7 ? 'strongly' : corr > 0.3 ? 'somewhat' : corr > -0.3 ? 'only weakly' : 'in opposite directions'} (correlation{' '}
            <span className="figure">{corr.toFixed(2)}</span>). Past results do not predict future ones.
          </span>
        ) : (
          'Past results do not predict future ones.'
        )
      }
    >
      <div className="space-y-4">
        {measures.map(([label, k, signed]) => {
          const max = Math.max(1e-9, ...items.map((i) => Math.abs(i[k] ?? 0)))
          return (
            <div key={k}>
              <p className="mb-1.5 text-caption font-medium text-fg-muted">{label}</p>
              <ul className="space-y-1.5">
                {items.map((i, n) => (
                  <li key={i.symbol} className="grid grid-cols-[6.5rem_minmax(0,1fr)_4rem] items-center gap-3 text-dense">
                    <span className="flex items-center gap-1.5 font-medium text-fg">
                      <AssetLogo item={{ symbol: i.symbol, name: i.name }} size="xs" />
                      <span className="figure truncate">{i.symbol}</span>
                    </span>
                    <span aria-hidden className="h-2 overflow-hidden rounded-full bg-surface-2">
                      <span className="block h-full rounded-full" style={{ width: `${(Math.abs(i[k] ?? 0) / max) * 100}%`, background: SEGMENT[n % SEGMENT.length] }} />
                    </span>
                    <span className={cn('figure text-right', signed && (i[k] ?? 0) < 0 ? 'text-negative' : 'text-fg')}>{pct(i[k], signed)}</span>
                  </li>
                ))}
              </ul>
            </div>
          )
        })}
      </div>
    </Card>
  )
}

export function AdvisorBlock({ block }: { block: Block }) {
  switch (block.type) {
    case 'metrics':
      return <MetricsBlock b={block} />
    case 'holdings':
      return <HoldingsBlock b={block} />
    case 'findings':
      return <FindingsBlock b={block} />
    case 'alternatives':
      return <AlternativesBlock b={block} />
    case 'scenario':
      return <ScenarioBlock b={block} />
    case 'history':
      return <HistoryBlock b={block} />
    case 'backtest':
      return <BacktestBlock b={block} />
    case 'instruments':
      return <InstrumentsBlock b={block} />
    case 'comparison':
      return <ComparisonBlock b={block} />
    case 'profile':
      return (
        <Card
          title={`Your profile · ${block.label as string}`}
          footer={
            block.assumed ? (
              <Link to="/profile" className="font-medium text-accent hover:underline">
                Answer the profile questions
              </Link>
            ) : undefined
          }
        >
          <p className="text-body-sm text-fg-muted">{block.text as string}</p>
        </Card>
      )
    case 'proposal':
      return (
        <Card title="Proposal ready for your review" className="border-accent/40">
          <p className="text-body-sm text-fg">{block.title as string}</p>
          <div className="mt-3 flex flex-wrap items-center gap-3">
            <Button size="sm" variant="primary" asChild>
              <Link to="/portfolios/$portfolioId" params={{ portfolioId: block.portfolio_id as string }}>
                Review proposal
              </Link>
            </Button>
            <span className="text-dense text-fg-subtle">Nothing changes until you approve.</span>
          </div>
        </Card>
      )
    case 'notice':
      return (
        <Card>
          <p className="text-body-sm text-fg-muted">{block.text as string}</p>
        </Card>
      )
    default:
      return null
  }
}
