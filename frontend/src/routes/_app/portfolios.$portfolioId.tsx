import { useQuery } from '@tanstack/react-query'
import { Link, createFileRoute, useNavigate } from '@tanstack/react-router'
import { ArrowRight, Check, ChevronDown, CloudLightning, MessageSquareText, Pencil, Sparkles, X } from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { Metric } from '@/components/data/metric'
import { AlertsPanel, staleAlertIssue } from '@/components/investor/alerts'
import { DataNotice } from '@/components/data/data-status'
import { AllocationBar } from '@/components/investor/allocation'
import { AssetLogo } from '@/components/market/market-bits'
import { topInsight } from '@/components/investor/portfolio-summary'
import { RiskInsights, dataIssues } from '@/components/investor/risk-insights'
import { AllocationRibbon, GrowthArea, RiskBearing } from '@/components/viz/portfolio-viz'
import { ErrorState } from '@/components/states/states'
import { Button } from '@/components/ui/button'
import { Panel, Skeleton } from '@/components/ui/primitives'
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
import { formatDay, formatPercent, formatPrice } from '@/lib/format'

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
  const titleId = `review-${proposal.id}`
  return (
    <section aria-labelledby={titleId} className="rounded-[var(--radius-panel)] border border-accent/40 bg-surface">
      <div className="border-b border-line px-5 py-4 sm:px-6">
        <h2 id={titleId} className="font-display text-[1.75rem] leading-tight">
          {portfolio.current_version === 0 ? 'Review your new portfolio' : 'Review proposed changes'}
        </h2>
        <p className="mt-1 text-dense text-fg-muted">
          Nothing is changed until you approve. Approving records your decision; Quantara never places trades.
        </p>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-left text-body-sm" aria-label="Proposed changes">
          <thead className="border-b border-line text-caption text-fg-subtle">
            <tr>
              <th className="px-5 py-2 font-medium sm:px-6">Investment</th>
              <th className="px-3 py-2 font-medium">Change</th>
              <th className="hidden w-[34%] px-3 py-2 font-medium md:table-cell">
                <span className="sr-only">Share before and after</span>
              </th>
              <th className="px-3 py-2 text-right font-medium">Now</th>
              <th className="px-5 py-2 text-right font-medium sm:px-6">After</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {proposal.changes.map((c) => {
              const sym = String(c.symbol)
              const name = proposal.holdings.find((h) => h.symbol === sym)?.name ?? sym
              const from = Number(c.from)
              const to = Number(c.to)
              return (
                <tr key={sym}>
                  <td className="px-5 py-2.5 sm:px-6">
                    <span className="flex items-center gap-2.5">
                      <AssetLogo item={{ symbol: sym, name, asset_class: sym === 'CASH' ? 'cash' : 'equity' }} size="sm" />
                      <span className="min-w-0">
                        <span className="block truncate text-dense font-semibold text-fg">{name}</span>
                        <span className="figure block text-caption text-fg-subtle">{sym}</span>
                      </span>
                    </span>
                  </td>
                  <td className="px-3 py-2.5 text-dense text-fg-muted">{CHANGE_LABEL[String(c.kind)] ?? String(c.kind)}</td>
                  <td className="hidden px-3 py-2.5 md:table-cell" aria-hidden>
                    {/* Before (outline) and after (filled) on one 0–100% track. */}
                    <span className="relative block h-3 rounded-full bg-surface-2">
                      <span className="absolute inset-y-0 left-0 rounded-full bg-accent/80" style={{ width: `${to * 100}%` }} />
                      {from > 0 ? (
                        <span className="absolute inset-y-0 left-0 rounded-full border-2 border-fg/40" style={{ width: `${from * 100}%` }} />
                      ) : null}
                    </span>
                  </td>
                  <td className="figure px-3 py-2.5 text-right text-fg-muted">{formatPercent(from, { dp: 1 })}</td>
                  <td className="figure px-5 py-2.5 text-right font-semibold text-fg sm:px-6">
                    {formatPercent(to, { dp: 1 })}
                    {amount ? <span className="block text-caption font-normal text-fg-subtle">{formatPrice(to * amount)}</span> : null}
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      <div className="flex flex-wrap items-center gap-2 border-t border-line px-5 py-3 sm:px-6">
        <Button variant="primary" disabled={decide.isPending} onClick={() => decide.mutate({ id: proposal.id, approve: true })}>
          <Check aria-hidden /> Approve
        </Button>
        <Button disabled={decide.isPending} onClick={() => decide.mutate({ id: proposal.id, approve: false })}>
          <X aria-hidden /> Reject
        </Button>
        <span className="text-caption text-fg-subtle">Prepared {formatDay(proposal.created_at)}</span>
      </div>
      {decide.error ? <ErrorState error={decide.error} title="Couldn't record your decision" className="m-4" /> : null}
    </section>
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

/** The coordinated agent review, run on demand; its result reads as a short report. */
function FullReview({ portfolioId }: { portfolioId: string }) {
  const review = useReview(portfolioId)
  const r = review.data
  return (
    <section aria-labelledby="review-title" className="rounded-[var(--radius-panel)] bg-frame px-5 py-6 text-frame-fg sm:px-7">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div className="max-w-2xl">
          <h2 id="review-title" className="font-display text-[1.75rem] leading-tight">
            A full review
          </h2>
          <p className="mt-1 text-body-sm text-frame-muted">
            Quantara’s agents check the data, your profile, the risks and better-fitting mixes together, and say what to look at next.
          </p>
        </div>
        <Button
          className="shrink-0 bg-white text-frame hover:bg-frame-fg"
          disabled={review.isPending}
          onClick={() => review.mutate()}
        >
          {review.isPending ? 'Reviewing…' : r ? 'Run it again' : 'Run a full review'}
        </Button>
      </div>
      {review.isError ? <p className="mt-4 text-body-sm text-frame-muted">The review could not run just now.</p> : null}
      {r ? (
        <div className="mt-6 grid gap-8 border-t border-frame-muted/25 pt-5 lg:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)]">
          <div>
            <p className="text-[1.125rem] font-semibold leading-snug">{r.headline}</p>
            <ol className="mt-4 space-y-3">
              {(r.steps ?? []).map((st, n) => (
                <li key={st.agent} className="grid grid-cols-[1.5rem_minmax(0,1fr)] gap-2 text-dense">
                  <span
                    className={cn(
                      'figure font-display text-[1.1rem] leading-none',
                      st.status === 'attention' ? 'text-brass' : 'text-frame-muted',
                    )}
                  >
                    {n + 1}
                  </span>
                  <span>
                    <span className="font-semibold">{st.title}.</span> <span className="text-frame-muted">{st.text}</span>
                    {st.status === 'attention' ? <span className="sr-only"> Needs attention.</span> : null}
                  </span>
                </li>
              ))}
            </ol>
          </div>
          <ul className="divide-y divide-frame-muted/20 border-y border-frame-muted/20">
            {(r.next_steps ?? []).map((n) => {
              const link = NEXT_LINK[n.key]
              return (
                <li key={n.key} className="py-3">
                  {link ? (
                    <Link to={link.to} params={link.withId ? { portfolioId } : {}} className="inline-flex items-center gap-1 font-semibold text-frame-accent hover:underline">
                      {n.title} <ArrowRight aria-hidden className="size-3.5" />
                    </Link>
                  ) : (
                    <span className="font-semibold">{n.title}</span>
                  )}
                  <p className="text-dense text-frame-muted">{n.text}</p>
                </li>
              )
            })}
          </ul>
        </div>
      ) : null}
    </section>
  )
}

function SectionHead({ id, title, note, children }: { id: string; title: string; note?: ReactNode; children?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-3 border-b border-line pb-3">
      <div className="min-w-0">
        <h2 id={id} className="font-display text-[1.75rem] leading-none">
          {title}
        </h2>
        {note ? <p className="mt-1.5 text-dense text-fg-muted">{note}</p> : null}
      </div>
      {children}
    </div>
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
  const diag = risk.data?.diagnosis
  const hClass = (sym: string) => d.holdings.find((x) => x.symbol === sym)?.asset_class ?? (sym === 'CASH' ? 'cash' : 'equity')
  const hName = (sym: string) => d.holdings.find((x) => x.symbol === sym)?.name ?? sym
  const diagIssues = diag ? dataIssues(diag) : []
  // The diagnosis is computed now and its stale-price rule is policy-gated, so once it is loaded
  // it is the authority; monitor alerts only stand in while it loads.
  const issues = diag ? diagIssues : staleAlertIssue(alerts.data, d.id)
  const insight = topInsight(diag?.insights ?? [])
  const goal = GOALS.find((g) => g.value === d.goal)?.label
  const maxRisk = Math.max(0.0001, ...(a?.holdings ?? []).map((h) => Math.max(h.weight, h.risk_share.value ?? 0)))

  return (
    <div className="space-y-12">
      <header className="flex flex-col gap-5 lg:flex-row lg:items-end lg:justify-between">
        <div className="min-w-0">
          <p className="text-dense text-fg-muted">
            <Link to="/portfolios" className="hover:text-accent">
              Portfolios
            </Link>{' '}
            / {d.name}
          </p>
          <h1 className="mt-2 font-display text-[2.75rem] leading-[0.95] sm:text-[3.5rem]">{d.name}</h1>
          <p className="mt-3 text-body-sm text-fg-muted">
            {[
              goal,
              hasHoldings ? `${d.holdings.length} holding${d.holdings.length === 1 ? '' : 's'}` : null,
              d.notional_usd ? `planned amount ${formatPrice(d.notional_usd)} (yours, not a live balance)` : null,
              d.current_version > 0 ? `version ${d.current_version}` : null,
            ]
              .filter(Boolean)
              .join(', ')}
          </p>
        </div>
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
      </header>

      {pending.map((pr) => (
        <ProposalReview key={pr.id} proposal={pr} portfolio={d} />
      ))}

      {!hasHoldings ? (
        pending.length === 0 ? <p className="text-body-sm text-fg-muted">This portfolio has no approved holdings yet.</p> : null
      ) : (
        <>
          {/* ── Composition and where its risk stands ── */}
          <section aria-label="Overview" className="grid gap-10 lg:grid-cols-[minmax(0,1.25fr)_minmax(0,1fr)] lg:gap-16">
            <div className="min-w-0">
              <h2 className="text-body-sm font-semibold text-fg">What it holds</h2>
              <AllocationRibbon holdings={d.holdings} className="mt-4" />
            </div>
            <div className="min-w-0 lg:border-l lg:border-line lg:pl-12">
              {risk.isError ? (
                <ErrorState error={risk.error} title="Couldn't analyse this portfolio" onRetry={() => void risk.refetch()} />
              ) : !risk.data ? (
                <Skeleton className="h-48 w-full" />
              ) : a && !a.available ? (
                <p className="text-body-sm text-fg-muted">{a.unavailable_reason}</p>
              ) : diag ? (
                <>
                  {a?.volatility.value !== null && a?.volatility.value !== undefined ? (
                    <RiskBearing volatility={a.volatility.value} limit={diag.limits?.vol_max ?? null} profileLabel={diag.profile_label} />
                  ) : null}
                  <p className="mt-8 font-display text-[1.6rem] leading-tight">{insight ? insight.title : 'Within your limits'}</p>
                  <p className="mt-2 text-body-sm text-fg-muted">
                    {insight
                      ? insight.text
                      : `None of Quantara’s ${diag.checks_run} checks found a problem for a ${diag.profile_label} investor. That does not mean it cannot lose value.`}
                  </p>
                  {!profile.data ? (
                    <p className="mt-2 text-dense text-fg-subtle">
                      Judged as a {diag.profile_label} investor until you{' '}
                      <Link to="/profile" className="font-medium text-accent hover:underline">
                        set your profile
                      </Link>
                      .
                    </p>
                  ) : null}
                  <div className="mt-5 flex flex-wrap gap-2">
                    {insight ? (
                      <Button variant="primary" asChild>
                        <Link to="/portfolios/$portfolioId/improve" params={{ portfolioId: d.id }}>
                          Review a better-fitting mix <ArrowRight aria-hidden />
                        </Link>
                      </Button>
                    ) : null}
                    <Button variant="ghost" asChild>
                      <Link to="/advisor" search={{ portfolio: d.id }}>
                        <MessageSquareText aria-hidden /> Ask the advisor
                      </Link>
                    </Button>
                  </div>
                </>
              ) : null}
            </div>
          </section>

          {/* ── Past behaviour, with what qualifies it right beside it ── */}
          <section aria-labelledby="behaved-title">
            <SectionHead
              id="behaved-title"
              title="How it has behaved"
              note={
                a?.start && a.end
                  ? `Real closing prices from ${formatDay(a.start)} to ${formatDay(a.end)}. History, not a forecast.`
                  : 'Looking back over past prices.'
              }
            >
              <fieldset className="flex min-w-0 gap-0.5 rounded-[10px] bg-surface-2 p-0.5">
                <legend className="sr-only">Look-back period</legend>
                {LOOKBACKS.map((l) => (
                  <button
                    key={l}
                    type="button"
                    aria-pressed={l === lookback}
                    onClick={() => setLookback(l)}
                    className={cn(
                      'h-8 rounded-[8px] px-3 text-dense font-medium transition-colors',
                      l === lookback ? 'bg-surface text-fg shadow-[var(--shadow-panel)]' : 'text-fg-muted hover:text-fg',
                    )}
                  >
                    {LOOKBACK_LABEL[l]}
                  </button>
                ))}
              </fieldset>
            </SectionHead>
            <DataNotice issues={issues} className="mt-4" />
            {a ? (
              !a.available ? (
                <p className="py-5 text-body-sm text-fg-muted">{a.unavailable_reason}</p>
              ) : (
                <div className={cn('pt-6 transition-opacity', risk.isFetching && 'opacity-60')}>
                  <div className="grid grid-cols-1 gap-6 sm:grid-cols-3 sm:divide-x sm:divide-line [&>*]:sm:pl-6 [&>*:first-child]:sm:pl-0">
                    <Metric label="Change over the period" metric={a.period_return} signed size="lg" />
                    <Metric label="Typical yearly swing" metric={a.volatility} size="lg" />
                    <Metric label="Biggest fall" metric={a.max_drawdown} size="lg" />
                  </div>
                  {a.growth.length > 1 ? (
                    <GrowthArea points={a.growth} label="Change since the start" height={240} className="mt-8" />
                  ) : null}
                  <details className="group mt-6 border-t border-line pt-3">
                    <summary className="inline-flex cursor-pointer list-none items-center gap-1 text-dense text-fg-muted hover:text-fg">
                      More measures and how they were worked out
                      <ChevronDown aria-hidden className="size-3.5 transition-transform group-open:rotate-180" />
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
              )
            ) : null}
          </section>

          {a?.available ? (
            <div className="grid gap-12 xl:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)] [&>*]:min-w-0">
              {/* ── Each holding's share of the money against its share of the swings ── */}
              <section aria-labelledby="holdings-title">
                <SectionHead
                  id="holdings-title"
                  title="Holdings"
                  note="A holding whose risk bar is longer than its money bar adds more of the ups and downs than its size suggests."
                />
                <table className="mt-2 w-full table-fixed text-left text-body-sm" aria-label="Holdings">
                  <thead className="text-caption text-fg-subtle">
                    <tr>
                      <th className="py-2 pr-2 font-medium">Investment</th>
                      <th className="hidden w-[38%] px-2 py-2 font-medium sm:table-cell" aria-label="Money and risk, as bars">
                        <span className="inline-flex items-center gap-3">
                          <span className="inline-flex items-center gap-1.5">
                            <span aria-hidden className="h-2 w-3 rounded-sm bg-accent/80" /> Money
                          </span>
                          <span className="inline-flex items-center gap-1.5">
                            <span aria-hidden className="h-2 w-3 rounded-sm bg-brass" /> Risk
                          </span>
                        </span>
                      </th>
                      <th className="w-16 px-2 py-2 text-right font-medium">Share</th>
                      <th className="w-20 py-2 pl-2 text-right font-medium" title="How much of the portfolio's ups and downs come from this holding">
                        Of risk
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-line border-t border-line">
                    {a.holdings.map((h) => (
                      <tr key={h.symbol}>
                        <td className="py-2.5 pr-2">
                          <Link to="/markets/asset" search={{ symbol: h.symbol }} className="group flex min-w-0 items-center gap-2.5">
                            <AssetLogo item={{ symbol: h.symbol, name: h.name, asset_class: hClass(h.symbol) }} size="sm" />
                            <span className="min-w-0">
                              <span className="block truncate text-dense font-semibold text-fg group-hover:text-accent">{h.name}</span>
                              <span className="figure block text-caption text-fg-subtle">{h.symbol}</span>
                            </span>
                          </Link>
                        </td>
                        <td className="hidden px-2 py-2.5 sm:table-cell" aria-hidden>
                          <span className="block h-1.5 rounded-full bg-accent/80" style={{ width: `${(h.weight / maxRisk) * 100}%` }} />
                          <span
                            className="mt-1 block h-1.5 rounded-full bg-brass"
                            style={{ width: `${(Math.max(0, h.risk_share.value ?? 0) / maxRisk) * 100}%` }}
                          />
                        </td>
                        <td className="figure px-2 py-2.5 text-right text-fg">{formatPercent(h.weight, { dp: 1 })}</td>
                        <td className="figure py-2.5 pl-2 text-right text-fg-muted">
                          {h.risk_share.value === null ? '—' : formatPercent(h.risk_share.value, { dp: 1 })}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </section>
              <section aria-labelledby="made-title">
                <SectionHead id="made-title" title="What it's made of" />
                <div className="space-y-6 pt-4">
                  <AllocationBar label="By type of investment" items={a.by_asset_class} />
                  {a.by_sector.length > 0 ? (
                    <div>
                      <p className="mb-2 text-dense text-fg-muted">Industries (from individual stocks and industry funds)</p>
                      <AllocationBar label="By industry" items={a.by_sector} />
                    </div>
                  ) : null}
                </div>
              </section>
            </div>
          ) : null}

          {risk.data ? (
            <section aria-labelledby="checks-title">
              <SectionHead id="checks-title" title="All risk checks" note="Quantara’s rules, applied to this portfolio and your profile." />
              <Panel className="mt-4">
                <RiskInsights diagnosis={risk.data.diagnosis} />
              </Panel>
            </section>
          ) : null}

          <FullReview portfolioId={d.id} />

          <AlertsPanel portfolioId={d.id} dataNotice={false} />
        </>
      )}

      {/* ── Every approved version, each drawn as its own mix ── */}
      <section aria-labelledby="history-title">
        <SectionHead id="history-title" title="History" note="Every approved version is kept." />
        {d.versions.length === 0 ? (
          <p className="py-4 text-dense text-fg-muted">No approved versions yet.</p>
        ) : (
          <ol className="divide-y divide-line">
            {d.versions.map((v) => (
              <li key={v.version} className="grid gap-3 py-4 sm:grid-cols-[10rem_minmax(0,1fr)] sm:gap-6">
                <div>
                  <p className="text-body-sm font-semibold text-fg">Version {v.version}</p>
                  <p className="text-caption text-fg-muted">Approved {formatDay(v.created_at)}</p>
                </div>
                <div className="min-w-0">
                  <AllocationRibbon
                    legend={false}
                    labels={false}
                    height="h-2.5"
                    holdings={v.holdings.map((h) => ({ symbol: h.symbol, name: hName(h.symbol), weight: h.weight, asset_class: hClass(h.symbol) }))}
                  />
                  <p className="figure mt-2 text-caption text-fg-muted">
                    {v.holdings.map((h) => `${h.symbol} ${formatPercent(h.weight, { dp: 0 })}`).join(', ')}
                  </p>
                </div>
              </li>
            ))}
          </ol>
        )}
        {d.proposals.some((x) => x.status === 'rejected' || x.status === 'superseded') ? (
          <p className="border-t border-line pt-3 text-caption text-fg-subtle">
            {d.proposals.filter((x) => x.status === 'rejected').length} rejected and{' '}
            {d.proposals.filter((x) => x.status === 'superseded').length} outdated plans were not applied.
          </p>
        ) : null}
      </section>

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
  )
}
