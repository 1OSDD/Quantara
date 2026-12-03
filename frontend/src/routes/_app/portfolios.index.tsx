import { useQuery } from '@tanstack/react-query'
import { Link, createFileRoute } from '@tanstack/react-router'
import { BriefcaseBusiness, Plus } from 'lucide-react'
import { EmptyState, ErrorState, PageHeader } from '@/components/states/states'
import { Button } from '@/components/ui/button'
import { Badge, Panel, Skeleton } from '@/components/ui/primitives'
import { GOALS, portfoliosQuery } from '@/lib/domain'
import { formatIsoDate, formatPercent } from '@/lib/format'
import { AssetLogo } from '@/components/market/market-bits'

export const Route = createFileRoute('/_app/portfolios/')({
  component: PortfoliosPage,
})

function PortfoliosPage() {
  const q = useQuery(portfoliosQuery)
  const newButton = (
    <Button variant="primary" asChild>
      <Link to="/portfolios/new">
        <Plus aria-hidden /> New portfolio
      </Link>
    </Button>
  )
  return (
    <>
      <PageHeader
        title="Portfolios"
        description="Plan a mix of investments and see its risks. Nothing changes until you approve it, and Quantara never places trades."
        actions={newButton}
      />
      {q.isError ? (
        <ErrorState error={q.error} title="Couldn't load your portfolios" onRetry={() => void q.refetch()} />
      ) : q.isPending ? (
        <Skeleton className="h-40 w-full" />
      ) : q.data.length === 0 ? (
        <Panel>
          <EmptyState icon={BriefcaseBusiness} title="No portfolios yet" action={newButton}>
            Start with a few investments you're interested in. Quantara will show how the mix has behaved and point
            out risks in plain language.
          </EmptyState>
        </Panel>
      ) : (
        <ul className="grid grid-cols-[minmax(0,1fr)] gap-4 md:grid-cols-2 xl:grid-cols-3">
          {q.data.map((p) => (
            <li key={p.id} className="min-w-0">
              <Link
                to="/portfolios/$portfolioId"
                params={{ portfolioId: p.id }}
                className="block h-full rounded-[var(--radius-panel)] border border-line bg-surface p-5 hover:border-line-strong"
              >
                <div className="flex flex-wrap items-start justify-between gap-x-3 gap-y-2">
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-body-sm font-semibold text-fg">{p.name}</p>
                    <p className="text-dense text-fg-muted">
                      {GOALS.find((g) => g.value === p.goal)?.label ?? p.goal}
                    </p>
                  </div>
                  {p.pending_proposals > 0 ? <Badge tone="warning">Waiting for your approval</Badge> : null}
                </div>
                {p.holdings.length === 0 ? (
                  <p className="mt-4 text-dense text-fg-muted">No approved holdings yet.</p>
                ) : (
                  <ul className="mt-4 space-y-1">
                    {p.holdings.slice(0, 4).map((h) => (
                      <li key={h.symbol} className="flex items-center justify-between gap-3 text-dense">
                        <AssetLogo item={h} size="xs" />
                        <span className="min-w-0 flex-1 truncate text-fg">{h.name}</span>
                        <span className="figure text-fg-muted">{formatPercent(h.weight, { dp: 1 })}</span>
                      </li>
                    ))}
                    {p.holdings.length > 4 ? (
                      <li className="text-caption text-fg-subtle">and {p.holdings.length - 4} more</li>
                    ) : null}
                  </ul>
                )}
                <p className="mt-4 text-caption text-fg-subtle">Created {formatIsoDate(p.created_at)}</p>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </>
  )
}
