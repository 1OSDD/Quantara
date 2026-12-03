import { useQuery } from '@tanstack/react-query'
import { Link, createFileRoute, useNavigate } from '@tanstack/react-router'
import { ChevronLeft, ChevronRight, Search, Star } from 'lucide-react'
import { useEffect, useState, type ReactNode } from 'react'
import { FreshnessBadge } from '@/components/data/freshness-badge'
import { useReportFreshness } from '@/components/data/freshness-registry'
import { formatMetricValue } from '@/components/data/metric'
import { AssetLogo, ChangeChip, Sparkline } from '@/components/market/market-bits'
import { EmptyState, ErrorState, PageHeader } from '@/components/states/states'
import { Panel, Skeleton } from '@/components/ui/primitives'
import { cn } from '@/lib/cn'
import {
  marketOverviewQuery,
  marketPageQuery,
  useWatchlist,
  type InstrumentSummary,
  type MarketCategory,
  type MarketOverview,
  type MarketSort,
  type OverviewTile,
} from '@/lib/domain'
import { formatCompactCurrency, formatIsoDate, formatPercent } from '@/lib/format'

type Tab = 'overview' | Exclude<MarketCategory, 'all' | 'cash'>

const TABS: Array<{ value: Tab; label: string }> = [
  { value: 'overview', label: 'Overview' },
  { value: 'stocks', label: 'Stocks' },
  { value: 'etfs', label: 'ETFs' },
  { value: 'bonds', label: 'Bonds' },
  { value: 'commodities', label: 'Gold & commodities' },
  { value: 'crypto', label: 'Crypto' },
  { value: 'real_estate', label: 'Real estate' },
  { value: 'watchlist', label: 'Watchlist' },
]

const SORTS: Array<{ value: string; label: string; sort: MarketSort; descending: boolean; stocksOnly?: boolean }> = [
  { value: 'size', label: 'Largest companies', sort: 'size', descending: true, stocksOnly: true },
  { value: 'traded', label: 'Most traded', sort: 'traded', descending: true },
  { value: 'gainers', label: 'Biggest rise today', sort: 'change_1d', descending: true },
  { value: 'losers', label: 'Biggest fall today', sort: 'change_1d', descending: false },
  { value: 'year', label: 'Best past year', sort: 'return_1y', descending: true },
  { value: 'name', label: 'Name A–Z', sort: 'name', descending: false },
]

const PAGE = 25

interface MarketSearch {
  tab?: Tab
  q?: string
  sector?: string
  sort?: string
  page?: number
}

export const Route = createFileRoute('/_app/markets/')({
  validateSearch: (s: Record<string, unknown>): MarketSearch => ({
    tab: TABS.some((t) => t.value === s.tab) ? (s.tab as Tab) : undefined,
    q: typeof s.q === 'string' && s.q ? s.q : undefined,
    sector: typeof s.sector === 'string' && s.sector ? s.sector : undefined,
    sort: typeof s.sort === 'string' && SORTS.some((o) => o.value === s.sort) ? s.sort : undefined,
    page: typeof s.page === 'number' && s.page > 1 ? Math.floor(s.page) : undefined,
  }),
  component: MarketsPage,
})

function MarketsPage() {
  const search = Route.useSearch()
  const navigate = useNavigate({ from: Route.fullPath })
  const [text, setText] = useState(search.q ?? '')
  useEffect(() => {
    const t = setTimeout(() => {
      if ((search.q ?? '') !== text) void navigate({ search: (s) => ({ ...s, q: text || undefined, page: undefined }), replace: true })
    }, 250)
    return () => clearTimeout(t)
  }, [text, search.q, navigate])
  const tab: Tab = search.tab ?? 'overview'
  const searching = !!search.q

  return (
    <>
      <PageHeader
        title="Markets"
        description="Major markets, today's movers and every S&P 500 company, with the date of each price."
      />
      <div className="mb-5 flex flex-col gap-3">
        <label className="relative block">
          <span className="sr-only">Search by name or symbol</span>
          <Search aria-hidden className="pointer-events-none absolute top-1/2 left-3.5 size-4 -translate-y-1/2 text-fg-subtle" />
          <input
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="Search by name or symbol, e.g. Apple, Visa or SPY"
            className="h-11 w-full rounded-[var(--radius-control)] border border-line-strong/40 bg-surface pr-3 pl-10 text-body-sm text-fg shadow-[var(--shadow-panel)] placeholder:text-fg-subtle focus:border-accent"
          />
        </label>
        {!searching ? (
          <nav aria-label="Market sections" className="-mx-1 overflow-x-auto px-1">
            <ul className="flex min-w-max gap-1 border-b border-line">
              {TABS.map((t) => {
                const active = t.value === tab
                return (
                  <li key={t.value}>
                    <Link
                      to="/markets"
                      search={{ tab: t.value === 'overview' ? undefined : t.value }}
                      aria-current={active ? 'page' : undefined}
                      className={cn(
                        '-mb-px inline-flex h-10 items-center border-b-2 px-3 text-body-sm font-medium transition-colors',
                        active ? 'border-accent text-fg' : 'border-transparent text-fg-muted hover:border-line-strong/50 hover:text-fg',
                      )}
                    >
                      {t.value === 'watchlist' ? <Star aria-hidden className="mr-1.5 size-3.5" /> : null}
                      {t.label}
                    </Link>
                  </li>
                )
              })}
            </ul>
          </nav>
        ) : null}
      </div>
      {searching ? <Listing category="all" query={search.q} /> : tab === 'overview' ? <Overview /> : <Listing category={tab} />}
      <p className="mt-6 text-caption text-fg-subtle">
        Daily closing prices. Past performance does not predict future results. Quantara never places trades.
      </p>
    </>
  )
}

/* ── Overview ─────────────────────────────────────────────────────────────────────────────── */

function Overview() {
  const q = useQuery(marketOverviewQuery())
  if (q.isError) return <ErrorState error={q.error} title="Couldn't load the market overview" />
  if (!q.data) {
    return (
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {Array.from({ length: 8 }, (_, i) => (
          <Skeleton key={i} className="h-32" />
        ))}
      </div>
    )
  }
  const ov = q.data
  return (
    <div className="space-y-8">
      <section aria-labelledby="indicators-title">
        <SectionHead id="indicators-title" title="Major markets" note={ov.session ? `Closing prices, ${formatIsoDate(ov.session)}` : undefined} />
        <ul className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          {ov.indicators.map((t) => (
            <li key={t.key}>
              <IndicatorCard tile={t} />
            </li>
          ))}
        </ul>
      </section>

      <section aria-labelledby="movers-title">
        <SectionHead id="movers-title" title="Today's biggest moves" note="S&P 500 companies, change since the previous close" />
        <div className="grid gap-4 lg:grid-cols-2">
          <MoverList title="Rising" items={ov.gainers} empty="No company rose in the latest session." />
          <MoverList title="Falling" items={ov.losers} empty="No company fell in the latest session." />
        </div>
      </section>

      <div className="grid gap-4 lg:grid-cols-2 [&>*]:min-w-0">
        <section aria-labelledby="traded-title">
          <SectionHead id="traded-title" title="Most traded" note="By value traded in the latest session" />
          <MoverList items={ov.most_traded} empty="No trading data yet." extra="traded" />
        </section>
        <section aria-labelledby="largest-title">
          <SectionHead id="largest-title" title="Largest companies" note="By weight in the S&P 500" />
          <MoverList items={ov.largest} empty="No company data yet." extra="weight" />
        </section>
      </div>

      {ov.sectors.length ? <Sectors ov={ov} /> : null}

      <ul className="space-y-1 text-caption text-fg-subtle">
        {ov.notes.map((n) => (
          <li key={n}>{n}</li>
        ))}
      </ul>
    </div>
  )
}

function SectionHead({ id, title, note, children }: { id: string; title: string; note?: string; children?: ReactNode }) {
  return (
    <div className="mb-3 flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
      <h2 id={id} className="section-title">
        {title}
      </h2>
      {note ? <p className="text-dense text-fg-subtle">{note}</p> : null}
      {children}
    </div>
  )
}

function formatYieldChange(bps: number): string {
  const pts = bps / 100
  return `${pts > 0 ? '+' : pts < 0 ? '−' : ''}${Math.abs(pts).toFixed(2)} pts`
}

function IndicatorCard({ tile }: { tile: OverviewTile }) {
  useReportFreshness(tile.value.value === null ? null : tile.value.freshness)
  const isYield = tile.value.unit === 'ratio' && tile.symbol === null
  const value = tile.value.value === null ? '—' : isYield ? formatPercent(tile.value.value, { dp: 2 }) : formatMetricValue(tile.value)
  const body = (
    <div className="flex h-full flex-col rounded-[var(--radius-panel)] border border-line bg-surface p-4 shadow-[var(--shadow-panel)] transition-colors group-hover:border-accent/50">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="text-body-sm font-semibold text-fg">{tile.label}</p>
          <p className="truncate text-caption text-fg-subtle">
            {tile.via ? `Via ${tile.via.split(',')[0]} (ETF)` : tile.symbol ? 'Price in US dollars' : 'Yield, US Treasury'}
          </p>
        </div>
        {tile.value.freshness !== 'END_OF_DAY' ? <FreshnessBadge state={tile.value.freshness} /> : null}
      </div>
      <p className="figure mt-3 text-[1.5rem] font-semibold leading-none tracking-tight text-fg">{value}</p>
      <div className="mt-2 flex items-end justify-between gap-2">
        {isYield ? (
          <ChangeChip value={tile.change.value} format={formatYieldChange} epsilon={0.5} size="sm" />
        ) : (
          <ChangeChip value={tile.change.value} size="sm" />
        )}
        <Sparkline values={tile.spark} width={88} height={30} />
      </div>
    </div>
  )
  return tile.symbol ? (
    <Link
      to="/markets/asset"
      search={{ symbol: tile.symbol }}
      aria-label={`${tile.label}${tile.via ? `, via ${tile.symbol}` : ''}: ${value}`}
      className="group block h-full"
    >
      {body}
    </Link>
  ) : (
    <div className="group h-full">{body}</div>
  )
}

function MoverList({
  title,
  items,
  empty,
  extra,
}: {
  title?: string
  items: InstrumentSummary[]
  empty: string
  extra?: 'traded' | 'weight'
}) {
  return (
    <Panel className="overflow-hidden">
      {title ? <p className="border-b border-line px-4 py-2.5 text-dense font-semibold text-fg-muted">{title}</p> : null}
      {items.length === 0 ? (
        <p className="px-4 py-6 text-dense text-fg-subtle">{empty}</p>
      ) : (
        <ul className="divide-y divide-line">
          {items.map((i) => (
            <li key={i.symbol}>
              <Link
                to="/markets/asset"
                search={{ symbol: i.symbol }}
                aria-label={`${i.name} (${i.symbol})`}
                className="flex items-center gap-3 px-4 py-2.5 transition-colors hover:bg-surface-2/60"
              >
                <AssetLogo item={i} size="sm" />
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-body-sm font-medium text-fg">{i.name}</span>
                  <span className="block truncate text-caption text-fg-subtle">
                    {i.symbol}
                    {extra === 'traded' && i.traded_value?.value != null
                      ? ` · ${formatCompactCurrency(i.traded_value.value)} traded`
                      : extra === 'weight' && i.index_weight?.value != null
                        ? ` · ${formatPercent(i.index_weight.value, { dp: 2 })} of the S&P 500`
                        : i.sector
                          ? ` · ${i.sector}`
                          : ''}
                  </span>
                </span>
                <span className="figure text-body-sm text-fg">{formatMetricValue(i.last_close)}</span>
                <span className="w-[5.5rem] text-right">
                  <ChangeChip value={i.change_1d.value} size="sm" />
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </Panel>
  )
}

function Sectors({ ov }: { ov: MarketOverview }) {
  const max = Math.max(...ov.sectors.map((s) => Math.abs(s.median_change_1d.value ?? 0)), 0.005)
  return (
    <section aria-labelledby="sectors-title">
      <SectionHead id="sectors-title" title="Sectors today" note="Typical (median) change of the sector's S&P 500 companies" />
      <Panel className="px-4 py-3">
        <ul className="divide-y divide-line">
          {ov.sectors.map((s) => {
            const v = s.median_change_1d.value ?? 0
            const w = `${(Math.abs(v) / max) * 50}%`
            return (
              <li key={s.sector} className="grid grid-cols-[minmax(0,10rem)_1fr_auto] items-center gap-3 py-2 sm:grid-cols-[14rem_1fr_auto]">
                <Link
                  to="/markets"
                  search={{ tab: 'stocks', sector: s.sector }}
                  className="truncate text-dense text-fg hover:text-accent"
                >
                  {s.sector}
                  <span className="ml-1 text-fg-subtle">({s.companies})</span>
                </Link>
                <span aria-hidden className="relative h-2 rounded-full bg-surface-2">
                  <span className="absolute inset-y-0 left-1/2 w-px bg-line-strong/50" />
                  <span
                    className={cn('absolute inset-y-0 rounded-full', v >= 0 ? 'left-1/2 bg-positive' : 'right-1/2 bg-negative')}
                    style={{ width: w }}
                  />
                </span>
                <ChangeChip value={v} size="sm" />
              </li>
            )
          })}
        </ul>
      </Panel>
    </section>
  )
}

/* ── Listings (category tabs and search) ──────────────────────────────────────────────────── */

function Listing({ category, query }: { category: MarketCategory; query?: string }) {
  const search = Route.useSearch()
  const navigate = useNavigate({ from: Route.fullPath })
  const stocks = category === 'stocks'
  const sortKey = search.sort ?? (stocks ? 'size' : 'traded')
  const sort = SORTS.find((o) => o.value === sortKey) ?? SORTS[1]!
  const page = search.page ?? 1
  const q = useQuery(
    marketPageQuery({
      category,
      sector: stocks ? search.sector : undefined,
      q: query,
      sort: sort.sort,
      descending: sort.descending,
      limit: PAGE,
      offset: (page - 1) * PAGE,
    }),
  )
  const data = q.data
  const total = data?.total ?? 0
  const pages = Math.max(1, Math.ceil(total / PAGE))
  const go = (patch: Partial<MarketSearch>) => void navigate({ search: (s) => ({ ...s, ...patch }), replace: true })

  return (
    <Panel className="overflow-hidden">
      {!query ? (
        <div className="flex flex-col gap-3 border-b border-line px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
          <p className="text-dense text-fg-muted">
            {data ? (
              <>
                <span className="font-semibold text-fg">{total}</span> {total === 1 ? 'investment' : 'investments'}
              </>
            ) : (
              ' '
            )}
          </p>
          <div className="flex flex-wrap gap-2">
            {stocks && data?.sectors.length ? (
              <label className="flex items-center gap-2 text-dense text-fg-muted">
                Sector
                <select
                  value={search.sector ?? ''}
                  onChange={(e) => go({ sector: e.target.value || undefined, page: undefined })}
                  className="h-9 rounded-[var(--radius-control)] border border-line-strong/40 bg-surface px-2 text-dense text-fg"
                >
                  <option value="">All sectors</option>
                  {data.sectors.map((s) => (
                    <option key={s} value={s}>
                      {s}
                    </option>
                  ))}
                </select>
              </label>
            ) : null}
            <label className="flex items-center gap-2 text-dense text-fg-muted">
              Sort
              <select
                value={sort.value}
                onChange={(e) => go({ sort: e.target.value, page: undefined })}
                className="h-9 rounded-[var(--radius-control)] border border-line-strong/40 bg-surface px-2 text-dense text-fg"
              >
                {SORTS.filter((o) => stocks || !o.stocksOnly).map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label}
                  </option>
                ))}
              </select>
            </label>
          </div>
        </div>
      ) : (
        <p className="border-b border-line px-4 py-3 text-dense text-fg-muted">
          {data ? `${total} result${total === 1 ? '' : 's'} for “${query}”` : 'Searching…'}
        </p>
      )}

      {q.isError ? (
        <div className="p-4">
          <ErrorState error={q.error} title="Couldn't load investments" />
        </div>
      ) : !data ? (
        <div className="space-y-2 p-4">
          {Array.from({ length: 8 }, (_, i) => (
            <Skeleton key={i} className="h-12" />
          ))}
        </div>
      ) : data.items.length === 0 ? (
        category === 'watchlist' ? (
          <EmptyState icon={Star} title="Your watchlist is empty" art="map">
            Open any investment and choose Add to watchlist to follow it here.
          </EmptyState>
        ) : (
          <EmptyState icon={Search} title="Nothing found">
            Try a company name such as Apple, or a symbol such as AAPL.
          </EmptyState>
        )
      ) : (
        <>
          <table className="w-full table-fixed text-left">
            <caption className="sr-only">Investments</caption>
            <thead className="border-b border-line text-caption text-fg-subtle">
              <tr>
                <th scope="col" className="px-4 py-2 font-medium">
                  Name
                </th>
                <th scope="col" className="hidden w-28 px-2 py-2 font-medium md:table-cell">
                  <span className="sr-only">Trend, </span>1 month
                </th>
                <th scope="col" className="w-24 px-2 py-2 text-right font-medium sm:w-28">
                  Price
                </th>
                <th scope="col" className="w-[5.75rem] px-2 py-2 text-right font-medium sm:w-28">
                  Today
                </th>
                <th scope="col" className="hidden w-28 px-2 py-2 text-right font-medium lg:table-cell">
                  Past year
                </th>
                <th scope="col" className="w-12 px-2 py-2">
                  <span className="sr-only">Watchlist</span>
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {data.items.map((i) => (
                <Row key={i.symbol} i={i} />
              ))}
            </tbody>
          </table>
          {pages > 1 ? (
            <nav aria-label="Pages" className="flex items-center justify-between border-t border-line px-4 py-3 text-dense text-fg-muted">
              <span>
                {(page - 1) * PAGE + 1}–{Math.min(page * PAGE, total)} of {total}
              </span>
              <span className="flex gap-2">
                <button
                  type="button"
                  disabled={page <= 1}
                  onClick={() => go({ page: page - 1 > 1 ? page - 1 : undefined })}
                  className="inline-flex h-9 items-center gap-1 rounded-[var(--radius-control)] border border-line bg-surface px-3 text-fg hover:border-accent/50 disabled:opacity-50"
                >
                  <ChevronLeft aria-hidden className="size-4" /> Previous
                </button>
                <button
                  type="button"
                  disabled={page >= pages}
                  onClick={() => go({ page: page + 1 })}
                  className="inline-flex h-9 items-center gap-1 rounded-[var(--radius-control)] border border-line bg-surface px-3 text-fg hover:border-accent/50 disabled:opacity-50"
                >
                  Next <ChevronRight aria-hidden className="size-4" />
                </button>
              </span>
            </nav>
          ) : null}
        </>
      )}
    </Panel>
  )
}

function Row({ i }: { i: InstrumentSummary }) {
  const watch = useWatchlist()
  useReportFreshness(i.has_data ? i.freshness : null)
  // A change that rounds to 0.0% is shown neutral, not red or green.
  const y = i.return_1y.value
  const yTone = y === null || Math.abs(y) < 0.0005 ? 'text-fg-subtle' : y > 0 ? 'text-positive' : 'text-negative'
  const secondary = i.type === 'EQUITY' ? (i.sector ?? 'Stock') : i.symbol === 'CASH' ? 'Cash' : i.type_label
  return (
    <tr className="transition-colors hover:bg-surface-2/50">
      <td className="px-4 py-2.5">
        <Link
          to="/markets/asset"
          search={{ symbol: i.symbol }}
          aria-label={`${i.name} (${i.symbol})`}
          className="group flex min-w-0 items-center gap-3"
        >
          <AssetLogo item={i} />
          <span className="min-w-0">
            <span className="block truncate text-body-sm font-medium text-fg group-hover:text-accent">{i.name}</span>
            <span className="block truncate text-caption text-fg-subtle">
              {i.symbol === 'CASH' ? 'Cash' : i.symbol} · {secondary}
            </span>
          </span>
        </Link>
      </td>
      <td className="hidden px-2 py-2.5 md:table-cell">
        <Sparkline values={i.spark} width={92} height={26} />
      </td>
      {i.has_data ? (
        <>
          <td className="px-2 py-2.5 text-right">
            <span className="figure block text-body-sm text-fg">{formatMetricValue(i.last_close)}</span>
            {i.freshness !== 'END_OF_DAY' ? <FreshnessBadge state={i.freshness} className="justify-end" /> : null}
          </td>
          <td className="px-2 py-2.5 text-right">
            <ChangeChip value={i.change_1d.value} size="sm" />
          </td>
          <td className="hidden px-2 py-2.5 text-right lg:table-cell">
            <span className={cn('figure text-dense font-medium', yTone)}>
              {y === null ? '—' : formatPercent(y, { dp: 1, signed: Math.abs(y) >= 0.0005 })}
            </span>
          </td>
        </>
      ) : (
        <td colSpan={3} className="px-2 py-2.5 text-right text-caption text-fg-subtle">
          {i.symbol === 'CASH' ? 'Earns about the 3-month Treasury rate' : 'No price yet'}
        </td>
      )}
      <td className="px-2 py-2.5 text-right">
        {i.symbol === 'CASH' ? null : (
          <button
            type="button"
            aria-pressed={i.on_watchlist}
            aria-label={i.on_watchlist ? `Remove ${i.name} from watchlist` : `Add ${i.name} to watchlist`}
            disabled={watch.isPending}
            onClick={() => watch.mutate({ symbol: i.symbol, on: !i.on_watchlist })}
            className={cn(
              'inline-flex size-8 items-center justify-center rounded-full transition-colors hover:bg-surface-2',
              i.on_watchlist ? 'text-warning' : 'text-fg-subtle hover:text-fg',
            )}
          >
            <Star aria-hidden className={cn('size-4', i.on_watchlist && 'fill-current')} />
          </button>
        )}
      </td>
    </tr>
  )
}
