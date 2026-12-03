import { useQuery } from '@tanstack/react-query'
import { Link, createFileRoute } from '@tanstack/react-router'
import { ArrowLeft, Plus, Star } from 'lucide-react'
import { useState } from 'react'
import { PriceChart } from '@/components/charts/price-chart'
import { DataStatus } from '@/components/data/data-status'
import { AssetLogo, ChangeChip } from '@/components/market/market-bits'
import { Metric } from '@/components/data/metric'
import { ErrorState } from '@/components/states/states'
import { Button } from '@/components/ui/button'
import { Badge, Panel, PanelHeader, Skeleton } from '@/components/ui/primitives'
import { cn } from '@/lib/cn'
import { RANGES, historyQuery, instrumentQuery, useWatchlist, type Range } from '@/lib/domain'
import { formatIsoDate, formatPrice, providerLabel } from '@/lib/format'

export const Route = createFileRoute('/_app/markets/asset')({
  validateSearch: (s: Record<string, unknown>): { symbol: string } => ({
    symbol: typeof s.symbol === 'string' ? s.symbol : '',
  }),
  component: AssetPage,
})

function AssetPage() {
  const { symbol } = Route.useSearch()
  const [range, setRange] = useState<Range>('1Y')
  const detail = useQuery(instrumentQuery(symbol))
  const history = useQuery({ ...historyQuery(symbol, range), enabled: !!detail.data?.has_data })
  const watch = useWatchlist()

  const back = (
    <Link to="/markets" className="inline-flex items-center gap-1 text-dense text-fg-muted hover:text-fg">
      <ArrowLeft aria-hidden className="size-3.5" /> Markets
    </Link>
  )
  if (detail.isError) return <ErrorState error={detail.error} title="Couldn't load this investment" />
  if (detail.isPending) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-10 w-64" />
        <Skeleton className="h-72 w-full" />
      </div>
    )
  }
  const d = detail.data
  const ex = d.explanations

  const price = typeof d.last_close.value === 'number' ? d.last_close.value : null
  const rangePerf = d.performance.find((p) => p.period === range && !p.annualized)

  return (
    <>
      <div className="mb-3">{back}</div>
      <header className="mb-6 flex flex-col gap-5 border-b border-line pb-6 lg:flex-row lg:items-end lg:justify-between">
        <div className="flex min-w-0 items-start gap-4">
          <AssetLogo item={d} size="xl" />
          <div className="min-w-0">
            <h1 className="font-display text-[2.25rem] leading-none text-fg sm:text-[3rem]">{d.name}</h1>
            <p className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1 text-dense text-fg-muted">
              <span className="figure font-semibold text-fg">{d.symbol}</span>
              <span aria-hidden>·</span>
              <span>{d.type_label}</span>
              {d.sector ? (
                <>
                  <span aria-hidden>·</span>
                  <span>{d.sector}</span>
                </>
              ) : null}
              {d.sub_industry ? <span className="text-fg-subtle">({d.sub_industry})</span> : null}
              {d.tracks ? <Badge tone="info">Follows an index</Badge> : null}
            </p>
          </div>
        </div>
        <div className="flex flex-wrap items-end gap-x-6 gap-y-4">
          {price !== null ? (
            <div className="w-full sm:w-auto">
              <p className="font-sans text-[2.25rem] leading-none font-semibold tracking-tight text-fg tabular-nums">{formatPrice(price)}</p>
              <div className="mt-2 flex flex-wrap items-center gap-2">
                <ChangeChip value={typeof d.change_1d.value === 'number' ? d.change_1d.value : null} />
                <span className="text-caption text-fg-muted">last trading day</span>
              </div>
            </div>
          ) : null}
          <div className="grid w-full grid-cols-2 gap-2 sm:flex sm:w-auto sm:gap-3">
            <Button
              variant={d.on_watchlist ? 'secondary' : 'primary'}
              disabled={watch.isPending}
              onClick={() => watch.mutate({ symbol: d.symbol, on: !d.on_watchlist })}
              aria-pressed={d.on_watchlist}
            >
              <Star aria-hidden className={cn(d.on_watchlist && 'fill-current text-warning')} />
              {d.on_watchlist ? 'On your watchlist' : 'Add to watchlist'}
            </Button>
            {d.symbol !== 'CASH' ? (
              <Button asChild variant="secondary">
                <Link to="/portfolios/new" search={{ add: d.symbol }}>
                  <Plus aria-hidden /> Start a portfolio<span className="hidden sm:inline">&nbsp;with this</span>
                </Link>
              </Button>
            ) : null}
          </div>
        </div>
      </header>

      {!d.has_data ? (
        <Panel className="p-5">
          <p className="text-body-sm text-fg">{d.freshness_message}</p>
          <p className="mt-1 text-dense text-fg-muted">
            Quantara shows only real prices from its data providers; nothing is estimated in the meantime.
          </p>
        </Panel>
      ) : (
        <div className="space-y-4">
          <div className="grid gap-4 xl:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
            <Panel>
              <div className="flex flex-col gap-3 px-4 pt-4 sm:flex-row sm:flex-wrap sm:items-center sm:justify-between sm:px-5">
                <div>
                  <p className="text-body-sm font-semibold text-fg">Price history</p>
                  <p className="text-caption text-fg-muted">
                    Daily closes{d.basis_label ? ` · ${d.basis_label}` : ''}
                    {rangePerf && typeof rangePerf.metric.value === 'number' ? (
                      <>
                        {' · '}
                        <span className={cn('font-medium', rangePerf.metric.value >= 0 ? 'text-positive' : 'text-negative')}>
                          {rangePerf.metric.value >= 0 ? '+' : ''}
                          {(rangePerf.metric.value * 100).toFixed(1)}% over {rangePerf.label.toLowerCase()}
                        </span>
                      </>
                    ) : null}
                  </p>
                </div>
                {/* Segmented control: equal columns that always fit (8 ranges at 360px), no scrolling. */}
                <fieldset className="grid w-full grid-flow-col auto-cols-fr gap-0.5 rounded-lg bg-surface-2 p-0.5 sm:w-auto">
                  <legend className="sr-only">Time range</legend>
                  {RANGES.map((r) => (
                    <button
                      key={r}
                      type="button"
                      aria-pressed={r === range}
                      onClick={() => setRange(r)}
                      className={cn(
                        'h-8 min-w-0 rounded-md px-1 text-caption font-semibold tabular-nums transition-colors sm:min-w-10 sm:px-2',
                        r === range ? 'bg-surface text-fg shadow-sm' : 'text-fg-muted hover:text-fg',
                      )}
                    >
                      {r}
                    </button>
                  ))}
                </fieldset>
              </div>
              <div className="px-3 pt-2 pb-3 sm:px-5 sm:pb-4">
                {history.isError ? (
                  <ErrorState error={history.error} title="Couldn't load the price history" />
                ) : history.data ? (
                  <PriceChart
                    label={`${d.symbol} closing price`}
                    points={history.data.points.map((p) => ({ date: p.date, value: p.close }))}
                    format={(v) => formatPrice(v)}
                    height={340}
                  />
                ) : (
                  <Skeleton className="h-[260px] w-full sm:h-[384px]" />
                )}
                <DataStatus className="mt-2 px-2" items={[{ freshness: d.last_close.freshness, as_of: d.last_close.as_of }]} />
              </div>
            </Panel>

            <Panel>
              <PanelHeader title="Performance" description={d.risk.text} />
              <ul className="divide-y divide-line">
                {d.performance.map((p) => {
                  const v = p.metric.value
                  return (
                    <li key={p.period} className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 px-5 py-3">
                      <Metric label={p.label} metric={p.metric} signed />
                      {typeof v === 'number' ? (
                        <span aria-hidden className="relative h-1.5 w-20 rounded-full bg-surface-2">
                          <span
                            className={cn('absolute top-0 h-full rounded-full', v < 0 ? 'right-1/2 bg-negative' : 'left-1/2 bg-positive')}
                            style={{ width: `${Math.min(50, Math.abs(v) * 100)}%` }}
                          />
                          <span className="absolute -top-0.5 left-1/2 h-2.5 w-px bg-border-strong" />
                        </span>
                      ) : null}
                    </li>
                  )
                })}
              </ul>
            </Panel>
          </div>

          <section aria-labelledby="risk-plain">
            <div className="mb-3 flex items-baseline justify-between gap-4 border-b border-rule pb-2">
              <h2 id="risk-plain" className="section-title">
                Risk in plain terms
              </h2>
              <p className="hidden text-caption text-fg-subtle sm:block">Past behaviour, not a forecast</p>
            </div>
            <div className="grid gap-px overflow-hidden rounded-[var(--radius-panel)] border border-line bg-line sm:grid-cols-2 xl:grid-cols-5">
              {(
                [
                  ['Typical yearly swing', d.volatility_1y, ex.volatility],
                  ['Biggest fall, last year', d.max_drawdown_1y, ex.max_drawdown],
                  ['Biggest fall, all history', d.max_drawdown_all, ex.max_drawdown],
                  ['A bad day (1 in 20)', d.worst_day_95, ex.worst_day_95],
                  ['Moves with the US market', d.beta_1y, ex.beta],
                ] as const
              ).map(([label, m, help]) => (
                <div key={label} className="bg-surface px-5 py-4">
                  <Metric label={label} metric={m} />
                  {help ? <p className="mt-2 text-caption text-fg-muted">{help}</p> : null}
                </div>
              ))}
            </div>
          </section>

          <section aria-labelledby="about-title" className="grid items-start gap-4 lg:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
            <Panel className="p-5">
              <h2 id="about-title" className="text-body-sm font-semibold text-fg">
                About {d.name}
              </h2>
              <p className="mt-2 max-w-prose text-body-sm leading-relaxed text-fg-muted">{d.description}</p>
            </Panel>
            <Panel className="p-5">
              <h2 className="text-body-sm font-semibold text-fg">Key facts</h2>
              <dl className="mt-2 divide-y divide-line text-dense">
                {(
                  [
                    ['Ticker', d.symbol],
                    ['Type', d.type_label],
                    ['Asset class', d.asset_class_label],
                    ['Sector', d.sector],
                    ['Follows', d.tracks],
                    ['Region', d.region],
                    ['Price history from', d.history_start ? formatIsoDate(d.history_start) : null],
                    ['Price source', d.provider ? providerLabel(d.provider) : null],
                  ] as const
                )
                  .filter(([, v]) => !!v)
                  .map(([k, v]) => (
                    <div key={k} className="flex justify-between gap-4 py-2">
                      <dt className="text-fg-muted">{k}</dt>
                      <dd className="text-right font-medium text-fg">{v}</dd>
                    </div>
                  ))}
              </dl>
              {d.sector && d.sector_source ? <p className="mt-2 text-caption text-fg-subtle">Sector source: {d.sector_source}</p> : null}
            </Panel>
          </section>

          <section className="flex flex-col gap-4 rounded-[var(--radius-panel)] bg-navy px-6 py-5 text-navy-fg md:flex-row md:items-center md:justify-between">
            <div>
              <p className="text-caption font-semibold tracking-[0.12em] uppercase opacity-70">Thinking about {d.name}?</p>
              <p className="mt-1 text-[1.25rem] leading-snug font-semibold">See what it would do to your own portfolio before you decide.</p>
            </div>
            <div className="flex flex-wrap gap-2">
              <Link
                to="/advisor"
                className="inline-flex h-10 items-center rounded-[10px] bg-[#FAF7EF] px-4 text-body-sm font-semibold text-[#172A80] hover:bg-white"
              >
                Ask the advisor
              </Link>
              <Link
                to="/portfolios/new"
                className="inline-flex h-10 items-center rounded-[10px] border border-current/40 px-4 text-body-sm font-semibold hover:bg-white/10"
              >
                Build a portfolio
              </Link>
            </div>
          </section>
        </div>
      )}
      <p className="mt-4 text-caption text-fg-subtle">
        {ex.return} {d.provider ? `Prices from ${providerLabel(d.provider)}.` : ''}
      </p>
    </>
  )
}
