import { useQuery } from '@tanstack/react-query'
import { Link, createFileRoute, useNavigate } from '@tanstack/react-router'
import { ChevronDown, ChevronLeft, ChevronRight, Plus, Search, Star } from 'lucide-react'
import { useEffect, useState, type ReactNode } from 'react'
import { FreshnessBadge } from '@/components/data/freshness-badge'
import { useReportFreshness } from '@/components/data/freshness-registry'
import { formatMetricValue } from '@/components/data/metric'
import { AssetLogo, ChangeChip, Sparkline } from '@/components/market/market-bits'
import { EmptyState, ErrorState, PageHeader } from '@/components/states/states'
import { Skeleton } from '@/components/ui/primitives'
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
import { formatCompactCurrency, formatDay, formatPercent } from '@/lib/format'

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
      <PageHeader title="Markets" description="Discover what moved, browse every S&P 500 company and fund, and start a portfolio from anything you find." />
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
          <nav aria-label="Market sections" className="scrollbar-none -mx-1 overflow-x-auto px-1">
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
      <p className="mt-10 text-caption text-fg-subtle">
        Daily closing prices. Past performance does not predict future results.{' '}
        <Link to="/about" hash="data" className="underline underline-offset-2 hover:text-fg">
          Data sources
        </Link>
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
      <div className="space-y-8">
        <Skeleton className="h-36 w-full" />
        <Skeleton className="h-72 w-full" />
      </div>
    )
  }
  const ov = q.data
  return (
    <div className="space-y-14">
      <section aria-labelledby="indicators-title">
        <SectionHead id="indicators-title" title="Major markets" note={ov.session ? `Closing prices, ${formatDay(ov.session)}` : undefined} />
        {/* Hairline grid: the 1px gaps show the rule colour between cells. */}
        <ul className="grid grid-cols-2 gap-px border-y border-line bg-line xl:grid-cols-4">
          {ov.indicators.map((t) => (
            <li key={t.key} className="min-w-0 bg-canvas">
              <IndicatorCard tile={t} />
            </li>
          ))}
        </ul>
      </section>

      <section aria-labelledby="movers-title">
        <SectionHead id="movers-title" title="Today's biggest moves" note="S&P 500 companies, change since the previous close" />
        <Movers ov={ov} />
      </section>

      {ov.sectors.length ? <Sectors ov={ov} /> : null}

      <div className="grid gap-12 lg:grid-cols-2 [&>*]:min-w-0">
        <section aria-labelledby="traded-title">
          <SectionHead id="traded-title" title="Most traded" note="By value traded in the latest session" />
          <Ranked items={ov.most_traded} empty="No trading data yet." extra="traded" />
        </section>
        <section aria-labelledby="largest-title">
          <SectionHead id="largest-title" title="Largest companies" note="By weight in the S&P 500" />
          <Ranked items={ov.largest} empty="No company data yet." extra="weight" />
        </section>
      </div>

      {ov.notes.length ? (
        <details className="group text-dense">
          <summary className="inline-flex cursor-pointer list-none items-center gap-1 text-fg-muted hover:text-fg">
            About these figures <ChevronDown aria-hidden className="size-3.5 transition-transform group-open:rotate-180" />
          </summary>
          <ul className="mt-2 space-y-1 border-l border-line pl-3 text-fg-muted">
            {ov.notes.map((n) => (
              <li key={n}>{n}</li>
            ))}
          </ul>
        </details>
      ) : null}
    </div>
  )
}

function SectionHead({ id, title, note, children }: { id: string; title: string; note?: string; children?: ReactNode }) {
  return (
    <div className="mb-4 flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
      <h2 id={id} className="font-display text-[1.75rem] leading-none">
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

/** Value date when a figure is not from the latest close; badge for replayed or cached values. */
function WhenNote({ freshness, asOf }: { freshness: string; asOf?: string | null }) {
  if (freshness === 'REPLAY' || freshness === 'CACHED') return <FreshnessBadge state={freshness} />
  if (freshness === 'STALE' && asOf) return <span className="text-caption text-fg-subtle">close of {formatDay(asOf)}</span>
  return null
}

function IndicatorCard({ tile }: { tile: OverviewTile }) {
  useReportFreshness(tile.value.value === null ? null : tile.value.freshness)
  const isYield = tile.value.unit === 'ratio' && tile.symbol === null
  const value = tile.value.value === null ? '—' : isYield ? formatPercent(tile.value.value, { dp: 2 }) : formatMetricValue(tile.value)
  const body = (
    <div className="flex h-full flex-col px-4 py-5 transition-colors group-hover:bg-surface/70 sm:px-5">
      <p className="text-body-sm font-semibold text-fg">{tile.label}</p>
      <p className="truncate text-caption text-fg-subtle">
        {tile.via ? `Via ${tile.via.split(',')[0]} (ETF)` : tile.symbol ? 'Price in US dollars' : 'Yield, US Treasury'}
      </p>
      <p className="figure mt-4 font-display text-[1.9rem] leading-none text-fg sm:text-[2.25rem]">{value}</p>
      <div className="mt-2 flex flex-wrap items-center gap-2">
        {isYield ? (
          <ChangeChip value={tile.change.value} format={formatYieldChange} epsilon={0.5} size="sm" />
        ) : (
          <ChangeChip value={tile.change.value} size="sm" />
        )}
        <WhenNote freshness={tile.value.freshness} asOf={tile.value.as_of} />
      </div>
      <Sparkline values={tile.spark} width={220} height={40} className="mt-4 w-full max-w-full" />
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

/** Rising and falling side by side, each bar scaled to the day's largest move so the two
 * columns compare directly. */
function Movers({ ov }: { ov: MarketOverview }) {
  const all = [...ov.gainers, ...ov.losers].map((i) => Math.abs(i.change_1d.value ?? 0))
  const max = Math.max(...all, 0.005)
  const col = (title: string, items: InstrumentSummary[], empty: string, up: boolean) => (
    <div className="min-w-0">
      <h3 className={cn('mb-1 text-dense font-semibold', up ? 'text-positive' : 'text-negative')}>{title}</h3>
      {items.length === 0 ? (
        <p className="py-4 text-dense text-fg-subtle">{empty}</p>
      ) : (
        <ul className="divide-y divide-line border-t border-line">
          {items.map((i) => {
            const v = i.change_1d.value ?? 0
            return (
              <li key={i.symbol}>
                <Link
                  to="/markets/asset"
                  search={{ symbol: i.symbol }}
                  aria-label={`${i.name} (${i.symbol})`}
                  className="group grid grid-cols-[auto_minmax(0,1fr)_auto] items-center gap-x-3 py-2.5"
                >
                  <AssetLogo item={i} size="sm" />
                  <span className="min-w-0">
                    <span className="block truncate text-body-sm font-medium text-fg group-hover:text-accent">{i.name}</span>
                    <span aria-hidden className="mt-1 block h-1.5 rounded-full bg-surface-2">
                      <span
                        className={cn('block h-full rounded-full', up ? 'bg-positive/70' : 'bg-negative/70')}
                        style={{ width: `${Math.max(2, (Math.abs(v) / max) * 100)}%` }}
                      />
                    </span>
                  </span>
                  <span className="text-right">
                    <ChangeChip value={v} size="sm" />
                    <span className="figure mt-0.5 block text-caption text-fg-subtle">{i.symbol}</span>
                  </span>
                </Link>
              </li>
            )
          })}
        </ul>
      )}
    </div>
  )
  return (
    <div className="grid gap-8 lg:grid-cols-2 lg:gap-12">
      {col('Rising', ov.gainers, 'No company rose in the latest session.', true)}
      {col('Falling', ov.losers, 'No company fell in the latest session.', false)}
    </div>
  )
}

/** Numbered lists: the number is the rank the heading names. */
function Ranked({ items, empty, extra }: { items: InstrumentSummary[]; empty: string; extra: 'traded' | 'weight' }) {
  if (items.length === 0) return <p className="py-4 text-dense text-fg-subtle">{empty}</p>
  return (
    <ol className="divide-y divide-line border-t border-line">
      {items.map((i, n) => (
        <li key={i.symbol}>
          <Link
            to="/markets/asset"
            search={{ symbol: i.symbol }}
            aria-label={`${n + 1}. ${i.name} (${i.symbol})`}
            className="group flex items-center gap-3 py-2.5"
          >
            <span aria-hidden className="figure w-5 text-right font-display text-[1.1rem] text-fg-subtle">
              {n + 1}
            </span>
            <AssetLogo item={i} size="sm" />
            <span className="min-w-0 flex-1">
              <span className="block truncate text-body-sm font-medium text-fg group-hover:text-accent">{i.name}</span>
              <span className="block truncate text-caption text-fg-subtle">
                {i.symbol}
                {extra === 'traded' && i.traded_value?.value != null
                  ? `, ${formatCompactCurrency(i.traded_value.value)} traded`
                  : extra === 'weight' && i.index_weight?.value != null
                    ? `, ${formatPercent(i.index_weight.value, { dp: 2 })} of the S&P 500`
                    : ''}
              </span>
            </span>
            <span className="figure hidden text-body-sm text-fg sm:inline">{formatMetricValue(i.last_close)}</span>
            <span className="w-[5.5rem] text-right">
              <ChangeChip value={i.change_1d.value} size="sm" />
            </span>
          </Link>
        </li>
      ))}
    </ol>
  )
}

function Sectors({ ov }: { ov: MarketOverview }) {
  const sectors = [...ov.sectors].sort((a, b) => (b.median_change_1d.value ?? 0) - (a.median_change_1d.value ?? 0))
  const max = Math.max(...sectors.map((s) => Math.abs(s.median_change_1d.value ?? 0)), 0.005)
  return (
    <section aria-labelledby="sectors-title">
      <SectionHead id="sectors-title" title="Sectors today" note="Typical (median) change of each sector's S&P 500 companies" />
      <ul className="border-t border-line">
        {sectors.map((s) => {
          const v = s.median_change_1d.value ?? 0
          const w = `${(Math.abs(v) / max) * 50}%`
          return (
            <li key={s.sector} className="grid grid-cols-[minmax(0,9.5rem)_1fr_auto] items-center gap-3 border-b border-line py-2 sm:grid-cols-[15rem_1fr_6rem]">
              <Link to="/markets" search={{ tab: 'stocks', sector: s.sector }} className="truncate text-dense text-fg hover:text-accent">
                {s.sector}
                <span className="ml-1 text-fg-subtle">({s.companies})</span>
              </Link>
              <span aria-hidden className="relative h-5">
                <span className="absolute inset-y-0 left-1/2 w-px bg-line-strong/60" />
                <span
                  className={cn('absolute inset-y-1 rounded-[3px]', v >= 0 ? 'left-1/2 bg-positive/70' : 'right-1/2 bg-negative/70')}
                  style={{ width: w }}
                />
              </span>
              <span className="text-right">
                <ChangeChip value={v} size="sm" />
              </span>
            </li>
          )
        })}
      </ul>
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
    <div>
      {!query ? (
        <div className="flex flex-col gap-3 border-b border-line pb-3 sm:flex-row sm:items-center sm:justify-between">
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
        <p className="border-b border-line pb-3 text-dense text-fg-muted">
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
                <th scope="col" className="py-2 pr-2 font-medium">
                  Name
                </th>
                <th scope="col" className="hidden w-28 px-2 py-2 font-medium md:table-cell">
                  <span className="sr-only">Trend, </span>1 month
                </th>
                <th scope="col" className="w-24 px-2 py-2 text-right font-medium sm:w-28">
                  Price
                </th>
                <th scope="col" className="hidden w-28 px-2 py-2 text-right font-medium sm:table-cell">
                  Today
                </th>
                <th scope="col" className="hidden w-28 px-2 py-2 text-right font-medium lg:table-cell">
                  Past year
                </th>
                <th scope="col" className="w-10 py-2 pl-2 sm:w-[5.5rem]">
                  <span className="sr-only">Actions</span>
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
            <nav aria-label="Pages" className="flex items-center justify-between border-t border-line py-3 text-dense text-fg-muted">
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
    </div>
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
      <td className="py-2.5 pr-2">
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
            <span className="mt-0.5 block sm:hidden">
              <ChangeChip value={i.change_1d.value} size="sm" />
            </span>
            <WhenNote freshness={i.freshness} asOf={i.last_close.as_of} />
          </td>
          <td className="hidden px-2 py-2.5 text-right sm:table-cell">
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
      <td className="py-2.5 pl-2 text-right whitespace-nowrap">
        <Link
          to="/portfolios/new"
          search={{ add: i.symbol }}
          aria-label={`Start a portfolio with ${i.name}`}
          title="Start a portfolio with this"
          className="hidden size-8 items-center justify-center rounded-full text-fg-subtle transition-colors hover:bg-accent-weak hover:text-accent sm:inline-flex"
        >
          <Plus aria-hidden className="size-4" />
        </Link>
        {i.symbol === 'CASH' ? <span className="inline-block size-8" /> : (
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
