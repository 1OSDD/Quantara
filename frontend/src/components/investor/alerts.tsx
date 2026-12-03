import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { BellRing, RefreshCw, ThumbsDown, ThumbsUp, X } from 'lucide-react'
import { DataNotice, type DataIssue } from '@/components/data/data-status'
import { ErrorState } from '@/components/states/states'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/primitives'
import { cn } from '@/lib/cn'
import { alertsQuery, useAlertFeedback, useCheckAlerts, type AlertOut } from '@/lib/domain'
import { relativeTime } from '@/lib/format'

const ACTION: Record<string, { label: string; to: string }> = {
  portfolio: { label: 'Open portfolio', to: '/portfolios/$portfolioId' },
  risk: { label: 'See the risk review', to: '/portfolios/$portfolioId' },
  improve: { label: 'See a better-fitting mix', to: '/portfolios/$portfolioId/improve' },
  scenarios: { label: 'Run a what-if', to: '/portfolios/$portfolioId/scenarios' },
}

function AlertRow({ a }: { a: AlertOut }) {
  const fb = useAlertFeedback()
  const act = a.action ? ACTION[a.action] : undefined
  return (
    <li className="py-4">
      <div className="flex items-start gap-3">
        <span
          aria-hidden
          className={cn(
            'mt-1.5 size-2 shrink-0 rounded-full',
            a.severity === 'high' ? 'bg-negative' : a.severity === 'medium' ? 'bg-warning' : 'bg-accent',
          )}
        />
        <div className="min-w-0 flex-1">
          <p className="text-[0.9375rem] font-semibold text-fg">{a.title}</p>
          <p className="mt-0.5 text-dense text-fg-muted">{a.text}</p>
          <p className="mt-1 text-caption text-fg-subtle">
            {a.portfolio_name ? `${a.portfolio_name} · ` : ''}
            {relativeTime(a.created_at)}
          </p>
          <div className="mt-2.5 flex flex-wrap items-center gap-2">
            {act && a.portfolio_id ? (
              <Button size="sm" variant="secondary" asChild>
                <Link to={act.to} params={{ portfolioId: a.portfolio_id }}>
                  {act.label}
                </Link>
              </Button>
            ) : null}
            {a.feedback ? (
              <span className="text-caption text-fg-subtle">
                Thanks — marked {a.feedback === 'useful' ? 'useful' : 'not useful'}.
              </span>
            ) : (
              <>
                <Button size="sm" variant="ghost" disabled={fb.isPending} onClick={() => fb.mutate({ id: a.id, feedback: 'useful' })}>
                  <ThumbsUp aria-hidden /> Useful
                </Button>
                <Button
                  size="sm"
                  variant="ghost"
                  disabled={fb.isPending}
                  onClick={() => fb.mutate({ id: a.id, feedback: 'not_useful' })}
                >
                  <ThumbsDown aria-hidden /> Not useful
                </Button>
              </>
            )}
            <Button
              size="sm"
              variant="ghost"
              disabled={fb.isPending}
              onClick={() => fb.mutate({ id: a.id, feedback: 'dismiss' })}
              aria-label={`Dismiss: ${a.title}`}
            >
              <X aria-hidden /> Dismiss
            </Button>
          </div>
        </div>
      </div>
    </li>
  )
}

/** Open stale-price alerts for a portfolio as one data issue (or none). */
export function staleAlertIssue(alerts: AlertOut[] | undefined, portfolioId?: string): DataIssue[] {
  const stale = (alerts ?? []).filter(
    (a) => a.status === 'open' && a.kind === 'stale' && (!portfolioId || a.portfolio_id === portfolioId),
  )
  if (stale.length === 0) return []
  // Titles read "Prices for <name> haven't updated"; keep just the name.
  const names = [...new Set(stale.map((a) => a.title.replace(/^Prices for /, '').replace(/ haven't updated$/, '')))]
  return [
    {
      key: 'stale-alerts',
      title: stale.length === 1 ? 'A price has not updated' : `${stale.length} prices have not updated`,
      text: `The last known price is used for ${names.join(', ')}; figures that depend on it may be out of date.`,
      material: true,
    },
  ]
}

export function AlertsPanel({
  portfolioId,
  className,
  dataNotice = true,
  compact = false,
}: {
  portfolioId?: string
  className?: string
  /** Show the gathered stale-price notice here (off where the page already shows it). */
  dataNotice?: boolean
  /** Ledger column on Home: smaller heading, shorter empty state. */
  compact?: boolean
}) {
  const q = useQuery(alertsQuery)
  const check = useCheckAlerts()
  // Stale-price alerts are data issues, not portfolio events: they are gathered into the page's
  // single DataNotice (staleAlertIssue) instead of one row per holding here.
  const open = (q.data ?? []).filter(
    (a) => a.status === 'open' && a.kind !== 'stale' && (!portfolioId || a.portfolio_id === portfolioId),
  )
  return (
    <section aria-labelledby="attention-title" className={className}>
      <div className={cn('flex items-end justify-between gap-3', compact ? 'mb-2' : 'border-b border-rule pb-2')}>
        <h2 id="attention-title" className={cn('font-display leading-none', compact ? 'text-[1.5rem]' : 'text-[1.6rem]')}>
          What needs attention
        </h2>
        <Button size="sm" variant="ghost" onClick={() => check.mutate()} disabled={check.isPending}>
          <RefreshCw aria-hidden className={cn(check.isPending && 'animate-spin')} /> Check now
        </Button>
      </div>
      {dataNotice ? <DataNotice issues={staleAlertIssue(q.data, portfolioId)} className="mt-3" /> : null}
      {q.isPending ? <Skeleton className="mt-4 h-24 w-full" /> : null}
      {q.isError ? <ErrorState error={q.error} title="Alerts could not be loaded" className="mt-4" /> : null}
      {q.data && open.length === 0 ? (
        <div className="flex items-start gap-3 py-5 text-dense text-fg-muted">
          <BellRing aria-hidden className="mt-0.5 size-4 shrink-0 text-accent" />
          <p>
            {compact
              ? 'Nothing right now. Quantara checks every day for large moves, risk above your profile and due reviews.'
              : 'Nothing needs your attention right now. Quantara checks your portfolios every day for large price moves, risk above your profile, stale prices and due reviews.'}
          </p>
        </div>
      ) : (
        <ul className="divide-y divide-line">
          {open.slice(0, 6).map((a) => (
            <AlertRow key={a.id} a={a} />
          ))}
        </ul>
      )}
      {check.data ? (
        <output className="block pt-2 text-caption text-fg-subtle">
          Checked {check.data.portfolios} portfolio{check.data.portfolios === 1 ? '' : 's'}; {check.data.raised} new alert
          {check.data.raised === 1 ? '' : 's'}.
        </output>
      ) : null}
      <p className="pt-2 text-caption text-fg-subtle italic">Your feedback adjusts how sensitive these alerts are, within safe limits.</p>
    </section>
  )
}
