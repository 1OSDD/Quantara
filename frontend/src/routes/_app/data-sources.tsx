import { useQuery } from '@tanstack/react-query'
import { createFileRoute } from '@tanstack/react-router'
import { ExternalLink, KeyRound, Plug, ShieldAlert } from 'lucide-react'
import { ErrorState, PageHeader } from '@/components/states/states'
import { Badge, Dot, Panel, Skeleton, Tooltip } from '@/components/ui/primitives'
import type { Schemas } from '@/lib/api/client'
import { requireLab } from '@/lib/access'
import { cn } from '@/lib/cn'
import { formatIsoDate, formatInteger, formatTimestamp } from '@/lib/format'
import { dataCoverageQuery, dataSourcesQuery } from '@/lib/queries'

export const Route = createFileRoute('/_app/data-sources')({
  beforeLoad: requireLab,
  component: DataSourcesPage,
})

type Provider = Schemas['ProviderOut']

const VERIFICATION = {
  V: { label: 'Verified', tone: 'text-positive', help: 'Confirmed on the provider’s official page on the date shown.' },
  S: { label: 'Search only', tone: 'text-warning', help: 'Seen only in secondary sources; not yet confirmed officially.' },
  U: { label: 'Unknown', tone: 'text-negative', help: 'Not established. A verification spike must settle it before use.' },
} as const

function rateLimit(rl: Provider['rate_limit']): string {
  const parts: string[] = []
  const add = (v: unknown, unit: string) => {
    if (typeof v === 'number') parts.push(`${formatInteger(v)}/${unit}`)
  }
  add(rl.per_second, 's')
  add(rl.per_minute, 'min')
  add(rl.per_hour, 'h')
  add(rl.per_day, 'day')
  if (typeof rl.unique_symbols_per_month === 'number') parts.push(`${formatInteger(rl.unique_symbols_per_month)} symbols/mo`)
  if (rl.documented === false) parts.push('(not numerically documented)')
  return parts.join(' · ') || '—'
}

function yesNo(v: boolean | null | undefined): string {
  return v === true ? 'Yes' : v === false ? 'No' : 'Unknown'
}

const CONNECTION: Record<Provider['connection'], { label: string; tone: 'positive' | 'warning' | 'neutral' }> = {
  active: { label: 'Active', tone: 'positive' },
  partial: { label: 'Partly active', tone: 'warning' },
  not_configured: { label: 'Needs a key', tone: 'neutral' },
  not_built: { label: 'Not built yet', tone: 'neutral' },
}

function ConnectionBadge({ p }: { p: Provider }) {
  const c = CONNECTION[p.connection]
  return (
    <Tooltip content={`${p.connection_note} Keys live only in the server’s local .env and are never shown here.`}>
      <span tabIndex={0}>
        <Badge tone={c.tone}>
          <Dot tone={c.tone} /> {c.label}
        </Badge>
      </span>
    </Tooltip>
  )
}

function Spec({ label, value, tag }: { label: string; value: string; tag?: string | undefined }) {
  const v = tag ? VERIFICATION[tag as keyof typeof VERIFICATION] : undefined
  return (
    <div className="min-w-0">
      <dt className="text-caption text-fg-muted">{label}</dt>
      <dd className="mt-0.5 flex items-center gap-1.5 text-dense text-fg">
        <span className="truncate">{value}</span>
        {v ? (
          <Tooltip content={`${v.label}: ${v.help}`}>
            <span
              tabIndex={0}
              className={cn('rounded border border-line px-1 font-mono text-[0.6875rem] leading-4', v.tone)}
              aria-label={v.label}
            >
              {tag}
            </span>
          </Tooltip>
        ) : null}
      </dd>
    </div>
  )
}

function ProviderPanel({ p }: { p: Provider }) {
  const tag = (k: string) => p.verification[k]
  return (
    <Panel aria-labelledby={`p-${p.provider_id}`}>
      <div className="flex flex-col gap-3 border-b border-line px-5 py-4 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0">
          <h2 id={`p-${p.provider_id}`} className="text-body-sm font-semibold text-fg">
            {p.display_name}
          </h2>
          <p className="mt-0.5 text-dense text-fg-muted">{p.role}</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Badge>
            <KeyRound aria-hidden className="size-3" />
            {p.requires_credentials ? (p.credentials_configured ? 'Key present' : 'Key required') : 'No key'}
          </Badge>
          <ConnectionBadge p={p} />
        </div>
      </div>
      <dl className="grid grid-cols-2 gap-x-6 gap-y-4 px-5 py-4 md:grid-cols-4">
        <Spec label="Instruments" value={p.instrument_types.join(', ') || '—'} tag={tag('instrument_types')} />
        <Spec label="History from" value={formatIsoDate(p.history_start)} tag={tag('history_start')} />
        <Spec label="Adjustments" value={p.adjustments.join(', ') || '—'} tag={tag('adjustments')} />
        <Spec label="Dividends" value={yesNo(p.dividends)} tag={tag('dividends')} />
        <Spec
          label="Live stream"
          value={p.live_stream === 'none' ? 'None' : `${p.live_stream.toUpperCase()}${p.max_stream_symbols ? ` · ${p.max_stream_symbols} symbols` : ''}`}
          tag={tag('live_stream') ?? tag('max_stream_symbols')}
        />
        <Spec label="Rate limit" value={rateLimit(p.rate_limit)} tag={tag('rate_limit')} />
        <Spec label="Internal use only" value={yesNo(p.licence.internal_use_only as boolean | null)} tag={tag('licence')} />
        <Spec label="Redistribution" value={yesNo(p.licence.redistribution_allowed as boolean | null)} tag={tag('licence')} />
      </dl>
      <div className="space-y-2 border-t border-line px-5 py-3">
        <p className="flex gap-2 text-dense text-fg-muted">
          <ShieldAlert aria-hidden className="mt-0.5 size-4 shrink-0 text-fg-subtle" />
          <span>
            <span className="font-medium text-fg">Licence. </span>
            {String(p.licence.summary)}
            {p.licence.attribution_text ? ` Attribution: “${String(p.licence.attribution_text)}”` : ''}
          </span>
        </p>
        <div className="flex flex-wrap items-center gap-x-4 gap-y-0.5 text-caption text-fg-muted">
          <span>Researched {formatIsoDate(p.verified_on)}</span>
          {p.sources.map((s) => (
            <a
              key={s}
              href={s}
              target="_blank"
              rel="noreferrer noopener"
              className="inline-flex min-h-6 max-w-full items-center gap-1 truncate text-accent hover:underline"
            >
              {new URL(s).hostname.replace(/^www\./, '')}
              {new URL(s).pathname.length > 1 ? new URL(s).pathname : ''}
              <ExternalLink aria-hidden className="size-3 shrink-0" />
            </a>
          ))}
        </div>
      </div>
    </Panel>
  )
}

const STATE_LABEL: Record<string, string> = {
  END_OF_DAY: 'End of day',
  STALE: 'Stale',
  UNAVAILABLE: 'No price',
  MARKET_CLOSED: 'Market closed',
  CACHED: 'Cached',
  DELAYED: 'Delayed',
  LIVE: 'Live',
  REPLAY: 'Replay',
}

/** Coverage diagnostics moved here from the investor Markets page: how much of the universe has a
 * validated close, how fresh it is, and what the latest ingestion runs did. */
function Coverage() {
  const q = useQuery(dataCoverageQuery)
  if (q.isError) return <ErrorState error={q.error} title="Coverage unavailable" onRetry={() => void q.refetch()} />
  if (!q.data) return <Skeleton className="mb-4 h-64 rounded-[var(--radius-panel)]" />
  const c = q.data
  return (
    <Panel className="mb-4 overflow-hidden">
      <div className="flex flex-wrap items-baseline justify-between gap-2 border-b border-line px-5 py-3">
        <h2 className="text-body-sm font-semibold text-fg">Price coverage</h2>
        <p className="text-caption text-fg-subtle">
          Latest stored session {c.latest_session ? formatIsoDate(c.latest_session) : '—'}. Counts exclude cash.
        </p>
      </div>
      <table className="w-full text-left text-dense">
        <caption className="sr-only">Instruments with a validated close, by category</caption>
        <thead className="border-b border-line text-caption text-fg-subtle">
          <tr>
            <th scope="col" className="px-5 py-2 font-medium">Category</th>
            <th scope="col" className="px-3 py-2 text-right font-medium">Priced</th>
            <th scope="col" className="px-3 py-2 text-right font-medium">Listed</th>
            <th scope="col" className="hidden px-5 py-2 font-medium md:table-cell">Freshness</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-line">
          {c.rows.map((r) => (
            <tr key={r.category} className={r.category === 'all' ? 'font-semibold' : undefined}>
              <td className="px-5 py-2 text-fg">{r.label}</td>
              <td className={cn('px-3 py-2 text-right font-mono', r.priced < r.total ? 'text-warning' : 'text-fg')}>
                {formatInteger(r.priced)}
              </td>
              <td className="px-3 py-2 text-right font-mono text-fg-muted">{formatInteger(r.total)}</td>
              <td className="hidden px-5 py-2 text-fg-muted md:table-cell">
                {Object.entries(r.freshness)
                  .map(([k, v]) => `${STATE_LABEL[k] ?? k} ${v}`)
                  .join(' · ')}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="border-t border-line px-5 py-3">
        <h3 className="mb-2 text-dense font-semibold text-fg">Recent ingestion runs</h3>
        {c.runs.length === 0 ? (
          <p className="text-caption text-fg-subtle">No ingestion run recorded yet.</p>
        ) : (
          <ul className="space-y-1.5 text-caption text-fg-muted">
            {c.runs.map((r) => {
              const missing = Object.keys(r.unavailable)
              return (
                <li key={r.started_at} className="flex flex-wrap gap-x-3">
                  <span className="font-mono text-fg">{formatTimestamp(r.started_at)}</span>
                  <span>{r.trigger}</span>
                  <span className={r.status === 'ok' ? 'text-positive' : r.status === 'failed' ? 'text-negative' : 'text-warning'}>
                    {r.status}
                  </span>
                  <span>
                    {formatInteger(r.updated)} updated · {formatInteger(r.rows_written)} rows
                  </span>
                  {missing.length ? (
                    <Tooltip content={missing.map((s) => `${s}: ${r.unavailable[s]}`).join('; ')}>
                      <button type="button" className="cursor-help text-warning underline decoration-dotted">
                        {missing.length} unavailable
                      </button>
                    </Tooltip>
                  ) : null}
                  {r.deferred.length ? <span className="text-warning">{r.deferred.length} deferred (rate budget)</span> : null}
                  {Object.keys(r.flagged).length ? <span>{Object.keys(r.flagged).length} with flagged bars</span> : null}
                </li>
              )
            })}
          </ul>
        )}
      </div>
    </Panel>
  )
}

function DataSourcesPage() {
  const q = useQuery(dataSourcesQuery)
  return (
    <>
      <PageHeader
        title="Data Sources"
        description="Free-tier providers Quantara is designed to use, with what has been verified about each. Keys live only in the server’s local .env; this page shows whether one is present, never its value."
      />
      <Panel className="mb-4 flex flex-col gap-3 px-5 py-3 md:flex-row md:items-center md:justify-between">
        <p className="flex items-center gap-2 text-dense text-fg-muted">
          <Plug aria-hidden className="size-4 text-fg-subtle" />
          Alpaca, Tiingo and FRED adapters feed hourly scheduled ingestion; SEC EDGAR and CoinGecko are documented but not built. Nothing is simulated when a source is missing.
        </p>
        <ul className="flex flex-wrap gap-3 text-caption text-fg-muted" aria-label="Verification legend">
          {Object.entries(VERIFICATION).map(([k, v]) => (
            <li key={k} className="flex items-center gap-1.5">
              <span className={cn('rounded border border-line px-1 font-mono text-[0.6875rem] leading-4', v.tone)}>{k}</span>
              {v.label}
            </li>
          ))}
        </ul>
      </Panel>
      <Coverage />
      {q.isError ? (
        <ErrorState error={q.error} title="Provider registry unavailable" onRetry={() => void q.refetch()} />
      ) : !q.data ? (
        <div className="space-y-4">
          {[0, 1, 2].map((i) => (
            <Skeleton key={i} className="h-56 rounded-[var(--radius-panel)]" />
          ))}
        </div>
      ) : (
        <div className="space-y-4">
          {q.data.map((p) => (
            <ProviderPanel key={p.provider_id} p={p} />
          ))}
        </div>
      )}
    </>
  )
}
