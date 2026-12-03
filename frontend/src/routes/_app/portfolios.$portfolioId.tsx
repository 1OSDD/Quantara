import { useQuery } from '@tanstack/react-query'
import { Link, createFileRoute, useNavigate } from '@tanstack/react-router'
import { ArrowRight, Check, ChevronDown, CloudLightning, MessageSquareText, Pencil, Sparkles, X } from 'lucide-react'
import { useState } from 'react'
import { LineChart } from '@/components/charts/line-chart'
import { Metric, formatMetricValue } from '@/components/data/metric'
import { AlertsPanel, staleAlertIssue } from '@/components/investor/alerts'
import { DataNotice } from '@/components/data/data-status'
import { AllocationBar } from '@/components/investor/allocation'
import { AssetLogo } from '@/components/market/market-bits'
import { AllocationCard, InsightCard, ValueCard, topInsight } from '@/components/investor/portfolio-summary'
import { RiskInsights, dataIssues } from '@/components/investor/risk-insights'
import { ErrorState, PageHeader } from '@/components/states/states'
import { Button } from '@/components/ui/button'
import { Panel, PanelHeader, Skeleton } from '@/components/ui/primitives'
import { cn } from '@/lib/cn'
import {
  GOALS,
  LOOKBACKS,
  alertsQuery,
  portfolioQuery,
  profileQuery,
  riskQuery,
  useArchivePortfolio,
  useDecideProposal,
  useReview,
  type Lookback,
  type PortfolioDetail,
  type ProposalOut,
} from '@/lib/domain'
import { formatIsoDate, formatPercent, formatPrice } from '@/lib/format'

export const Route = createFileRoute('/_app/portfolios/$portfolioId')({
  component: PortfolioPage,
})

const LOOKBACK_LABEL: Record<Lookback, string> = { '1Y': '1 year', '3Y': '3 years', '5Y': '5 years' }

const CHANGE_LABEL: Record<string, string> = {
  add: 'Add',
  remove: 'Remove',
  increase: 'Increase',
  decrease: 'Reduce',
}


function ProposalReview({ proposal, portfolio }: { proposal: ProposalOut; portfolio: PortfolioDetail }) {
  const decide = useDecideProposal()
  const amount = portfolio.notional_usd
  return (
    <Panel className="border-accent/50 shadow-[var(--shadow-overlay)]">
      <PanelHeader
        title={portfolio.current_version === 0 ? 'Review your new portfolio' : 'Review proposed changes'}
        description="Nothing is changed until you approve. Approving records your decision; Quantara never places trades."
      />
      <div className="overflow-x-auto">
        <table className="w-full text-left text-body-sm" aria-label="Proposed changes">
          <thead className="border-b border-line text-dense text-fg-muted">
            <tr>
              <th className="px-5 py-2 font-medium">Change</th>
              <th className="px-3 py-2 font-medium">Investment</th>
              <th className="px-3 py-2 text-right font-medium">Now</th>
              <th className="px-5 py-2 text-right font-medium">After</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {proposal.changes.map((c) => {
              const name = proposal.holdings.find((h) => h.symbol === c.symbol)?.name ?? String(c.symbol)
              return (
                <tr key={String(c.symbol)}>
                  <td className="px-5 py-2 text-dense text-fg-muted">{CHANGE_LABEL[String(c.kind)] ?? String(c.kind)}</td>
                  <td className="px-3 py-2">
                    <span className="flex items-center gap-2.5">
                      <AssetLogo item={{ symbol: String(c.symbol), name, asset_class: String(c.symbol) === 'CASH' ? 'cash' : 'equity' }} size="sm" />
                      <span className="min-w-0">
                        <span className="figure block text-dense font-semibold text-fg">{String(c.symbol)}</span>
                        <span className="block truncate text-caption text-fg-muted">{name}</span>
                      </span>
                    </span>
                  </td>
                  <td className="px-3 py-2 text-right figure text-fg-muted">{formatPercent(Number(c.from), { dp: 1 })}</td>
                  <td className="px-5 py-2 text-right figure text-fg">
                    {formatPercent(Number(c.to), { dp: 1 })}
                    {amount ? <span className="ml-2 text-caption text-fg-subtle">{formatPrice(Number(c.to) * amount)}</span> : null}
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      <div className="flex flex-wrap items-center gap-2 border-t border-line px-5 py-3">
        <Button
          variant="primary"
          disabled={decide.isPending}
          onClick={() => decide.mutate({ id: proposal.id, approve: true })}
        >
          <Check aria-hidden /> Approve
        </Button>
        <Button disabled={decide.isPending} onClick={() => decide.mutate({ id: proposal.id, approve: false })}>
          <X aria-hidden /> Reject
        </Button>
        <span className="text-caption text-fg-subtle">Prepared {formatIsoDate(proposal.created_at)}</span>
      </div>
      {decide.error ? <ErrorState error={decide.error} title="Couldn't record your decision" className="m-4" /> : null}
    </Panel>
  )
}

const NEXT_LINK: Record<string, { to: string; withId?: boolean }> = {
  build: { to: '/portfolios/new' },
  markets: { to: '/markets' },
  profile: { to: '/profile' },
  risk: { to: '/portfolios/$portfolioId', withId: true },
  improve: { to: '/portfolios/$portfolioId/improve', withId: true },
  scenarios: { to: '/portfolios/$portfolioId/scenarios', withId: true },
}

/** Navy "next step" band (slide 04 "Suggested alternative"), with the coordinated agent review on demand. */
function NextStepBand({ portfolioId }: { portfolioId: string }) {
  const review = useReview(portfolioId)
  const r = review.data
  return (
    <section className="rounded-[var(--radius-panel)] bg-navy px-5 py-6 text-navy-fg sm:px-7">
      <div className="flex flex-col gap-5 lg:flex-row lg:items-end lg:justify-between">
        <div className="max-w-2xl">
          <p className="text-caption font-semibold tracking-[0.12em] uppercase opacity-70">Suggested next step</p>
          <p className="mt-1.5 font-display text-[2rem] leading-tight">Review a better-fitting mix</p>
          <p className="mt-1 text-body-sm opacity-85">
            Quantara compares mixes that respect your profile’s limits and shows what would change and why. Nothing
            changes until you approve.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button className="bg-[#FAF7EF] text-[#172A80] hover:bg-white" asChild>
            <Link to="/portfolios/$portfolioId/improve" params={{ portfolioId }}>
              Review alternative <ArrowRight aria-hidden />
            </Link>
          </Button>
          <Button
            variant="ghost"
            className="text-navy-fg hover:bg-white/10 hover:text-white"
            disabled={review.isPending}
            onClick={() => review.mutate()}
          >
            {review.isPending ? 'Reviewing…' : 'Run a full review'}
          </Button>
        </div>
      </div>
      {review.isError ? <p className="mt-4 text-body-sm opacity-85">The review could not run just now.</p> : null}
      {r ? (
        <div className="mt-6 grid gap-6 border-t border-white/20 pt-5 lg:grid-cols-2">
          <div>
            <p className="text-[1.125rem] font-semibold leading-snug">{r.headline}</p>
            <ol className="mt-3 space-y-2">
              {(r.steps ?? []).map((st) => (
                <li key={st.agent} className="flex gap-3 text-dense">
                  <span
                    aria-hidden
                    className={cn(
                      'mt-1.5 size-2 shrink-0 rounded-full',
                      st.status === 'attention' ? 'bg-[#F2977E]' : st.status === 'ok' ? 'bg-[#A3B5F2]' : 'bg-white/40',
                    )}
                  />
                  <span>
                    <span className="font-semibold">{st.title}.</span> <span className="opacity-85">{st.text}</span>
                  </span>
                </li>
              ))}
            </ol>
          </div>
          <ul className="space-y-2">
            {(r.next_steps ?? []).map((n) => {
              const link = NEXT_LINK[n.key]
              return (
                <li key={n.key} className="rounded-lg bg-white/10 px-4 py-3">
                  {link ? (
                    <Link to={link.to} params={link.withId ? { portfolioId } : {}} className="font-semibold hover:underline">
                      {n.title} →
                    </Link>
                  ) : (
                    <span className="font-semibold">{n.title}</span>
                  )}
                  <p className="text-dense opacity-80">{n.text}</p>
                </li>
              )
            })}
          </ul>
        </div>
      ) : null}
    </section>
  )
}

function PortfolioPage() {
  const { portfolioId } = Route.useParams()
  const navigate = useNavigate()
  const [lookback, setLookback] = useState<Lookback>('3Y')
  const p = useQuery(portfolioQuery(portfolioId))
  const profile = useQuery(profileQuery)
  const alerts = useQuery(alertsQuery)
  const hasHoldings = (p.data?.holdings.length ?? 0) > 0
  const risk = useQuery({ ...riskQuery(portfolioId, lookback), enabled: hasHoldings })
  const archive = useArchivePortfolio()

  if (p.isError) return <ErrorState error={p.error} title="Couldn't load this portfolio" />
  if (p.isPending) return <Skeleton className="h-96 w-full" />
  const d = p.data
  const pending = d.proposals.filter((x) => x.status === 'pending')
  const a = risk.data?.analytics
  const openAlerts = (alerts.data ?? []).filter((x) => x.status === 'open' && x.kind !== 'stale' && x.portfolio_id === d.id).length
  const hClass = (sym: string) => d.holdings.find((x) => x.symbol === sym)?.asset_class ?? 'equity'
  const diagIssues = risk.data ? dataIssues(risk.data.diagnosis) : []
  const issues = diagIssues.some((i) => i.key === 'RSK-DQ-003') ? diagIssues : [...staleAlertIssue(alerts.data, d.id), ...diagIssues]

  return (
    <>
      <PageHeader
        eyebrow={
          <span>
            <Link to="/portfolios" className="hover:text-accent">
              Portfolios
            </Link>{' '}
            / {d.name}
          </span>
        }
        title={d.name}
        description={GOALS.find((g) => g.value === d.goal)?.label}
        actions={
          <div className="flex flex-wrap gap-2">
            <Button asChild variant="primary">
              <Link to="/portfolios/$portfolioId/improve" params={{ portfolioId: d.id }}>
                <Sparkles aria-hidden /> Improve
              </Link>
            </Button>
            <Button asChild>
              <Link to="/portfolios/$portfolioId/scenarios" params={{ portfolioId: d.id }}>
                <CloudLightning aria-hidden /> What-ifs
              </Link>
            </Button>
            <Button asChild>
              <Link to="/portfolios/new" search={{ edit: d.id }}>
                <Pencil aria-hidden /> Change holdings
              </Link>
            </Button>
          </div>
        }
      />

      <div className="space-y-6">
        <DataNotice issues={issues} />
        {pending.map((pr) => (
          <ProposalReview key={pr.id} proposal={pr} portfolio={d} />
        ))}

        {!hasHoldings ? (
          pending.length === 0 ? (
            <Panel className="p-5 text-dense text-fg-muted">This portfolio has no approved holdings yet.</Panel>
          ) : null
        ) : (
          <>
            <div className="grid gap-4 lg:grid-cols-[minmax(0,0.85fr)_minmax(0,1.15fr)]">
              <ValueCard
                name={d.name}
                notional={d.notional_usd}
                holdings={d.holdings}
                extra={[
                  { label: 'Risk profile', value: profile.data?.profile_label ?? 'Not set' },
                  ...(a?.available ? [{ label: 'Typical yearly swing', value: formatMetricValue(a.volatility) }] : []),
                  { label: 'Open alerts', value: openAlerts, tone: openAlerts > 0 ? ('negative' as const) : undefined },
                ]}
                footer={
                  <Button size="sm" variant="ghost" asChild>
                    <Link to="/advisor" search={{ portfolio: d.id }}>
                      <MessageSquareText aria-hidden /> Ask the advisor about it
                    </Link>
                  </Button>
                }
              />
              <AllocationCard name={d.name} holdings={d.holdings} />
            </div>

            {risk.isError ? (
              <ErrorState error={risk.error} title="Couldn't analyse this portfolio" onRetry={() => void risk.refetch()} />
            ) : !risk.data ? (
              <Skeleton className="h-40 w-full" />
            ) : (
              <InsightCard insight={topInsight(risk.data.diagnosis.insights)} portfolioId={d.id} />
            )}

            <NextStepBand portfolioId={d.id} />

            <section aria-labelledby="behaved-title">
              <div className="flex flex-wrap items-end justify-between gap-3 border-b border-rule pb-2">
                <div>
                  <h2 id="behaved-title" className="section-title">
                    How it has behaved
                  </h2>
                  <p className="mt-1 text-dense text-fg-muted">
                    {a?.start && a.end
                      ? `Real prices from ${formatIsoDate(a.start)} to ${formatIsoDate(a.end)}. History, not a forecast.`
                      : 'Looking back over past prices.'}
                  </p>
                </div>
                <fieldset className="flex min-w-0 gap-1">
                  <legend className="sr-only">Look-back period</legend>
                  {LOOKBACKS.map((l) => (
                    <button
                      key={l}
                      type="button"
                      aria-pressed={l === lookback}
                      onClick={() => setLookback(l)}
                      className={cn(
                        'h-8 rounded-full px-3 text-dense font-medium',
                        l === lookback ? 'bg-accent text-accent-fg' : 'text-fg-muted hover:bg-surface',
                      )}
                    >
                      {LOOKBACK_LABEL[l]}
                    </button>
                  ))}
                </fieldset>
              </div>
              {a ? (
                !a.available ? (
                  <p className="py-5 text-body-sm text-fg-muted">{a.unavailable_reason}</p>
                ) : (
                  <div className={cn('grid gap-8 pt-5 xl:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)] [&>*]:min-w-0', risk.isFetching && 'opacity-60')}>
                    <div>
                      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
                        <Metric label="Change over the period" metric={a.period_return} signed size="lg" />
                        <Metric label="Typical yearly swing" metric={a.volatility} size="lg" />
                        <Metric label="Biggest fall" metric={a.max_drawdown} size="lg" />
                      </div>
                      {a.growth.length > 1 ? (
                        <div className="mt-6">
                          <LineChart
                            label={d.notional_usd ? 'Value of the portfolio amount' : 'Growth of 100'}
                            points={a.growth}
                            format={(v) => (d.notional_usd ? formatPrice(v) : v.toFixed(1))}
                          />
                          <p className="mt-2 text-caption text-fg-subtle">
                            {d.notional_usd
                              ? `What ${formatPrice(d.notional_usd)} invested in this mix at the start would have become.`
                              : 'What 100 invested in this mix at the start would have become.'}
                          </p>
                        </div>
                      ) : null}
                      <details className="group mt-5 rounded-lg border border-line px-4 py-2">
                        <summary className="flex cursor-pointer list-none items-center gap-2 py-1 text-dense text-fg">
                          <ChevronDown aria-hidden className="size-4 transition-transform group-open:rotate-180" />
                          More measures and how they were worked out
                        </summary>
                        <div className="grid grid-cols-2 gap-x-4 gap-y-5 py-4 sm:grid-cols-3">
                          <Metric label="Per year, on average" metric={a.annual_return} signed />
                          <Metric label="A bad day (1 in 20)" metric={a.var_95} />
                          <Metric label="Spread like this many equal holdings" metric={a.effective_holdings} />
                        </div>
                        <ul className="space-y-0.5 border-t border-line py-3 text-caption text-fg-subtle">
                          {a.assumptions.map((x) => (
                            <li key={x}>{x}</li>
                          ))}
                        </ul>
                      </details>
                    </div>
                    <div className="space-y-6">
                      <Panel>
                        <PanelHeader title="Holdings" />
                        <div className="overflow-x-auto">
                        <table className="w-full text-left text-body-sm" aria-label="Holdings">
                          <thead className="border-b border-line text-caption text-fg-subtle">
                            <tr>
                              <th className="px-5 py-2 font-medium">Investment</th>
                              <th className="px-3 py-2 text-right font-medium">Share</th>
                              <th className="px-5 py-2 text-right font-medium whitespace-nowrap" title="How much of the portfolio's ups and downs come from this holding">Share of risk</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-line">
                            {a.holdings.map((h) => (
                              <tr key={h.symbol}>
                                <td className="px-5 py-2">
                                  <span className="flex items-center gap-2.5">
                                    <AssetLogo item={{ symbol: h.symbol, name: h.name, asset_class: hClass(h.symbol) }} size="sm" />
                                    <span className="min-w-0">
                                      <span className="figure block text-dense font-semibold text-fg">{h.symbol}</span>
                                      <span className="block max-w-[11rem] truncate text-caption text-fg-muted sm:max-w-none">{h.name}</span>
                                    </span>
                                  </span>
                                </td>
                                <td className="figure px-3 py-2 text-right text-fg">{formatPercent(h.weight, { dp: 1 })}</td>
                                <td className="figure px-5 py-2 text-right text-fg-muted">
                                  {h.risk_share.value === null ? '—' : formatPercent(h.risk_share.value, { dp: 1 })}
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                        </div>
                      </Panel>
                      <Panel>
                        <PanelHeader title="What it's made of" />
                        <div className="space-y-5 px-5 pb-5">
                          <AllocationBar label="By type of investment" items={a.by_asset_class} />
                          {a.by_sector.length > 0 ? (
                            <div>
                              <p className="mb-2 text-dense text-fg-muted">Industries (from individual stocks and industry funds)</p>
                              <AllocationBar label="By industry" items={a.by_sector} />
                            </div>
                          ) : null}
                        </div>
                      </Panel>
                    </div>
                  </div>
                )
              ) : null}
            </section>

            {risk.data ? (
              <section aria-labelledby="checks-title">
                <h2 id="checks-title" className="section-title border-b border-line pb-2">
                  All risk checks
                </h2>
                <Panel className="mt-4">
                  <RiskInsights diagnosis={risk.data.diagnosis} />
                </Panel>
              </section>
            ) : null}

            <AlertsPanel portfolioId={d.id} dataNotice={false} />
          </>
        )}

        <Panel>
          <PanelHeader title="History" description="Every approved version is kept." />
          {d.versions.length === 0 ? (
            <p className="p-5 text-dense text-fg-muted">No approved versions yet.</p>
          ) : (
            <ul className="divide-y divide-line">
              {d.versions.map((v) => (
                <li key={v.version} className="flex flex-wrap items-center justify-between gap-2 px-5 py-3">
                  <div>
                    <p className="text-body-sm text-fg">Version {v.version}</p>
                    <p className="text-caption text-fg-muted">Approved {formatIsoDate(v.created_at)}</p>
                  </div>
                  <p className="text-dense text-fg-muted">
                    {v.holdings.map((h) => `${h.symbol} ${formatPercent(h.weight, { dp: 0 })}`).join(' · ')}
                  </p>
                </li>
              ))}
            </ul>
          )}
          {d.proposals.some((x) => x.status === 'rejected' || x.status === 'superseded') ? (
            <p className="border-t border-line px-5 py-2.5 text-caption text-fg-subtle">
              {d.proposals.filter((x) => x.status === 'rejected').length} rejected and{' '}
              {d.proposals.filter((x) => x.status === 'superseded').length} outdated plans were not applied.
            </p>
          ) : null}
        </Panel>

        <div className="flex justify-end">
          <Button
            variant="ghost"
            disabled={archive.isPending}
            onClick={() => {
              if (window.confirm('Remove this portfolio from your list? Its history is kept.')) {
                archive.mutate(d.id, { onSuccess: () => void navigate({ to: '/portfolios' }) })
              }
            }}
          >
            Remove portfolio
          </Button>
        </div>
      </div>
    </>
  )
}
