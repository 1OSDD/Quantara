import { useQuery } from '@tanstack/react-query'
import { Link, createFileRoute } from '@tanstack/react-router'
import { BriefcaseBusiness, Plus } from 'lucide-react'
import { EmptyState, ErrorState, PageHeader } from '@/components/states/states'
import { Button } from '@/components/ui/button'
import { Panel, Skeleton } from '@/components/ui/primitives'
import { GOALS, portfoliosQuery } from '@/lib/domain'
import { formatDay, formatPercent } from '@/lib/format'
import { AllocationRibbon } from '@/components/viz/portfolio-viz'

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
        description="Plan a mix of investments and see its risks. Nothing changes until you approve it."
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
        <ul className="divide-y divide-line border-y border-line">
          {q.data.map((p) => {
            const goal = GOALS.find((g) => g.value === p.goal)?.label ?? p.goal
            return (
              <li key={p.id}>
                <Link
                  to="/portfolios/$portfolioId"
                  params={{ portfolioId: p.id }}
                  className="group grid gap-5 py-7 transition-colors md:grid-cols-[minmax(0,0.9fr)_minmax(0,1.1fr)] md:gap-12"
                >
                  <div className="min-w-0">
                    <p className="font-display text-[2rem] leading-none text-fg group-hover:text-accent sm:text-[2.25rem]">{p.name}</p>
                    <p className="mt-2 text-dense text-fg-muted">
                      {[goal, `${p.holdings.length} holding${p.holdings.length === 1 ? '' : 's'}`, `created ${formatDay(p.created_at)}`].join(', ')}
                    </p>
                    {p.pending_proposals > 0 ? (
                      <p className="mt-3 inline-flex items-center gap-2 text-dense font-medium text-accent">
                        <span aria-hidden className="size-2 rounded-full bg-brass" />
                        Waiting for your approval
                      </p>
                    ) : null}
                  </div>
                  <div className="min-w-0 self-center">
                    {p.holdings.length === 0 ? (
                      <p className="text-dense text-fg-muted">No approved holdings yet.</p>
                    ) : (
                      <>
                        <AllocationRibbon holdings={p.holdings} legend={false} height="h-8" />
                        <p className="figure mt-2 truncate text-caption text-fg-muted">
                          {p.holdings
                            .slice()
                            .sort((a, b) => b.weight - a.weight)
                            .map((h) => `${h.symbol === 'CASH' ? 'Cash' : h.symbol} ${formatPercent(h.weight, { dp: 0 })}`)
                            .join(', ')}
                        </p>
                      </>
                    )}
                  </div>
                </Link>
              </li>
            )
          })}
        </ul>
      )}
    </>
  )
}
