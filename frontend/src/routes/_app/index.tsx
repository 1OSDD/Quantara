import { useQuery } from '@tanstack/react-query'
import { Link, createFileRoute } from '@tanstack/react-router'
import { ArrowRight, Plus } from 'lucide-react'
import { useState } from 'react'
import { AdvisorIcon, PortfoliosIcon } from '@/components/brand/nav-icons'
import { formatMetricValue } from '@/components/data/metric'
import { starterSuggestions } from '@/components/investor/advisor-suggestions'
import { AlertsPanel } from '@/components/investor/alerts'
import { byClass, topInsight } from '@/components/investor/portfolio-summary'
import { ASSET_CLASS, AssetLogo, ChangeChip, Sparkline } from '@/components/market/market-bits'
import { ErrorState } from '@/components/states/states'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/primitives'
import { AllocationRibbon, GrowthArea, RiskBearing } from '@/components/viz/portfolio-viz'
import { cn } from '@/lib/cn'
import {
  instrumentsQuery,
  marketOverviewQuery,
  portfoliosQuery,
  profileQuery,
  riskQuery,
  type PortfolioOut,
} from '@/lib/domain'
import { formatDay, formatPercent } from '@/lib/format'

export const Route = createFileRoute('/_app/')({
  component: HomePage,
})

function greeting(d = new Date()) {
  const h = d.getHours()
  return h < 5 ? 'Good evening' : h < 12 ? 'Good morning' : h < 18 ? 'Good afternoon' : 'Good evening'
}

const today = () => new Date().toLocaleDateString(undefined, { weekday: 'long', month: 'long', day: 'numeric' })

/* ── The featured portfolio: allocation on the left, its risk bearing and verdict on the right ── */

function PortfolioHero({ p, profileSet }: { p: PortfolioOut; profileSet: boolean }) {
  const risk = useQuery(riskQuery(p.id, '3Y'))
  const insight = topInsight(risk.data?.diagnosis.insights ?? [])
  const classes = byClass(p.holdings)
  const lead = classes[0]
  const a = risk.data?.analytics
  const d = risk.data?.diagnosis
  return (
    <section aria-labelledby="hero-name" className="grid gap-10 lg:grid-cols-[minmax(0,1.25fr)_minmax(0,1fr)] lg:gap-16">
      <div className="min-w-0">
        <h2 id="hero-name" className="font-display text-[2.75rem] leading-[0.95] text-fg sm:text-[3.5rem]">
          <Link to="/portfolios/$portfolioId" params={{ portfolioId: p.id }} className="hover:text-accent">
            {p.name}
          </Link>
        </h2>
        <p className="mt-3 text-body-sm text-fg-muted">
          {p.holdings.length} holding{p.holdings.length === 1 ? '' : 's'}
          {lead ? ` · ${formatPercent(lead.weight, { dp: 0 })} ${(ASSET_CLASS[lead.label]?.label ?? lead.label).toLowerCase()}` : ''}
          {p.notional_usd ? ` · planned amount $${p.notional_usd.toLocaleString()} (yours, not a live balance)` : ''}
        </p>
        <AllocationRibbon holdings={p.holdings} className="mt-8" />
      </div>

      <div className="min-w-0 lg:border-l lg:border-line lg:pl-12">
        {risk.isPending ? <Skeleton className="h-48 w-full" /> : null}
        {risk.isError ? <ErrorState error={risk.error} title="The risk review could not be loaded" /> : null}
        {a && !a.available ? <p className="text-body-sm text-fg-muted">{a.unavailable_reason}</p> : null}
        {a?.available && d ? (
          <>
            {a.volatility.value !== null && a.volatility.value !== undefined ? (
              <RiskBearing volatility={a.volatility.value} limit={d.limits?.vol_max ?? null} profileLabel={d.profile_label} />
            ) : null}
            <div className="mt-8">
              <p className="font-display text-[1.75rem] leading-tight text-fg">
                {insight ? insight.title : 'Within your limits'}
              </p>
              <p className="mt-2 text-body-sm text-fg-muted">
                {insight
                  ? insight.text
                  : `None of Quantara’s ${d.checks_run} checks found a problem for a ${d.profile_label} investor. That does not mean it cannot lose value.`}
              </p>
              {!profileSet ? (
                <p className="mt-2 text-dense text-fg-subtle">
                  Judged as a {d.profile_label} investor until you{' '}
                  <Link to="/profile" className="font-medium text-accent hover:underline">
                    set your profile
                  </Link>
                  .
                </p>
              ) : null}
              <div className="mt-5 flex flex-wrap gap-2">
                {insight ? (
                  <Button variant="primary" asChild>
                    <Link to="/portfolios/$portfolioId/improve" params={{ portfolioId: p.id }}>
                      Review a better-fitting mix <ArrowRight aria-hidden />
                    </Link>
                  </Button>
                ) : null}
                <Button variant={insight ? 'secondary' : 'primary'} asChild>
                  <Link to="/portfolios/$portfolioId" params={{ portfolioId: p.id }}>
                    Open portfolio
                  </Link>
                </Button>
                {p.pending_proposals > 0 ? (
                  <Button variant="secondary" asChild>
                    <Link to="/portfolios/$portfolioId" params={{ portfolioId: p.id }}>
                      {p.pending_proposals} change{p.pending_proposals === 1 ? '' : 's'} to approve
                    </Link>
                  </Button>
                ) : null}
              </div>
            </div>
          </>
        ) : null}
      </div>
    </section>
  )
}

/* ── The ledger row: past growth, what needs attention, questions to ask ── */

function PastGrowth({ p }: { p: PortfolioOut }) {
  const risk = useQuery(riskQuery(p.id, '3Y'))
  const a = risk.data?.analytics
  if (!a?.available || a.growth.length < 2) return <p className="text-dense text-fg-muted">Past results appear once there is enough shared price history.</p>
  return (
    <div>
      <GrowthArea points={a.growth} label={`Since ${formatDay(a.start, { month: true })}`} />
      <dl className="mt-4 grid grid-cols-2 gap-4 border-t border-line pt-4">
        <div>
          <dt className="text-caption text-fg-subtle">Average per year</dt>
          <dd className="figure mt-0.5 text-body-sm font-semibold text-fg">{formatMetricValue(a.annual_return, { signed: true })}</dd>
        </div>
        <div>
          <dt className="text-caption text-fg-subtle">Worst fall</dt>
          <dd className="figure mt-0.5 text-body-sm font-semibold text-fg">{formatMetricValue(a.max_drawdown)}</dd>
        </div>
      </dl>
      <p className="mt-3 text-caption text-fg-subtle">The current mix held over this period. Past results, not a forecast.</p>
    </div>
  )
}

function AskAdvisor({ p }: { p: PortfolioOut }) {
  const asks = starterSuggestions(p.holdings).filter((s) => !s.to).slice(0, 3)
  return (
    <div>
      <ul className="divide-y divide-line border-y border-line">
        {asks.map((s) => (
          <li key={s.text}>
            <Link
              to="/advisor"
              search={{ portfolio: p.id, ask: s.text }}
              className="group flex items-start gap-3 py-3 text-body-sm text-fg hover:text-accent"
            >
              <AdvisorIcon aria-hidden className="mt-0.5 size-[18px] shrink-0 text-fg-subtle group-hover:text-accent" />
              <span className="flex-1">{s.text}</span>
            </Link>
          </li>
        ))}
      </ul>
      <Link to="/advisor" search={{ portfolio: p.id }} className="mt-3 inline-flex text-dense font-medium text-accent hover:underline">
        Ask something else
      </Link>
    </div>
  )
}

function Ledger({ p }: { p: PortfolioOut }) {
  return (
    <div className="grid gap-10 border-t border-line pt-8 lg:grid-cols-3 lg:gap-0 lg:divide-x lg:divide-line">
      <section aria-labelledby="past-title" className="lg:pr-8">
        <h2 id="past-title" className="mb-4 font-display text-[1.5rem] leading-none">
          How it has behaved
        </h2>
        <PastGrowth p={p} />
      </section>
      <section className="lg:px-8">
        <AlertsPanel portfolioId={p.id} dataNotice={false} compact />
      </section>
      <section aria-labelledby="ask-title" className="lg:pl-8">
        <h2 id="ask-title" className="mb-4 font-display text-[1.5rem] leading-none">
          Ask the Advisor
        </h2>
        <AskAdvisor p={p} />
      </section>
    </div>
  )
}

/* ── Markets at the last close and the watchlist ── */

function MarketBand() {
  const q = useQuery(marketOverviewQuery())
  const watch = useQuery(instrumentsQuery({ watchlist: true }))
  const tiles = (q.data?.indicators ?? []).slice(0, 4)
  return (
    <section aria-labelledby="mkt-title" className="rounded-[var(--radius-sheet)] bg-surface-2/60 p-5 sm:p-8">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <h2 id="mkt-title" className="font-display text-[1.75rem] leading-none">
          Markets
        </h2>
        <p className="text-caption text-fg-subtle">{q.data?.session ? `Closing prices, ${formatDay(q.data.session)}` : ''}</p>
      </div>
      {q.isPending ? <Skeleton className="mt-5 h-24 w-full" /> : null}
      <div className="mt-6 grid gap-8 xl:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)] xl:gap-12">
        <ul className="grid grid-cols-2 gap-x-6 gap-y-6 md:grid-cols-4">
          {tiles.map((t) => (
            <li key={t.key} className="min-w-0">
              <Link
                to="/markets/asset"
                search={{ symbol: t.symbol ?? '' }}
                disabled={!t.symbol}
                className="group block"
              >
                <p className="truncate text-dense font-medium text-fg group-hover:text-accent">{t.label}</p>
                <p className="truncate text-caption text-fg-subtle">{t.via ? `Via ${t.via} (fund)` : ' '}</p>
                <Sparkline values={t.spark} width={140} height={34} className="mt-2 w-full max-w-[140px]" />
                <div className="mt-1.5 flex items-center gap-2">
                  <span className="figure text-body-sm font-semibold text-fg">{formatMetricValue(t.value)}</span>
                  <ChangeChip value={t.change.value} size="sm" />
                </div>
              </Link>
            </li>
          ))}
        </ul>
        <div className="min-w-0">
          <div className="flex items-baseline justify-between border-b border-line pb-2">
            <h3 className="text-body-sm font-semibold text-fg">Your watchlist</h3>
            <Link to="/markets" className="text-dense text-accent hover:underline">
              Explore markets
            </Link>
          </div>
          {watch.data && watch.data.length === 0 ? (
            <p className="py-4 text-dense text-fg-muted">Follow investments from Markets and they appear here.</p>
          ) : null}
          <ul className="divide-y divide-line">
            {(watch.data ?? []).slice(0, 5).map((i) => (
              <li key={i.symbol}>
                <Link to="/markets/asset" search={{ symbol: i.symbol }} className="flex items-center gap-3 py-2.5 hover:text-accent">
                  <AssetLogo item={i} size="sm" />
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-dense font-medium text-fg">{i.name}</span>
                    <span className="figure block text-caption text-fg-subtle">{i.symbol}</span>
                  </span>
                  {i.has_data ? <ChangeChip value={i.change_1d.value} size="sm" /> : <span className="text-caption text-fg-subtle">No prices</span>}
                </Link>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </section>
  )
}

/* ── First visit: three ways to start, chosen by the investor ── */

function FirstPortfolio({ hasProfile }: { hasProfile: boolean }) {
  const paths = [
    {
      title: 'Build it in the Studio',
      text: 'Browse investments, drag them into your portfolio and shape the mix while Quantara checks it.',
      to: '/portfolios/new' as const,
      cta: 'Open the Studio',
    },
    {
      title: 'Ask the Advisor first',
      text: 'Describe what you want in your own words and get an explained starting point.',
      to: '/advisor' as const,
      cta: 'Start a conversation',
    },
  ]
  return (
    <section aria-labelledby="first-title" className="grid gap-10 lg:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)] lg:gap-16">
      <div>
        <h2 id="first-title" className="max-w-xl font-display text-[3rem] leading-[0.95] sm:text-[4.25rem]">
          Let’s chart your first portfolio.
        </h2>
        <p className="mt-5 max-w-lg text-[1.0625rem] text-fg-muted">
          Choose what to hold and how much of each. Quantara shows how the mix has behaved and what in it may not suit you,
          and nothing is saved until you approve it.
        </p>
        <p className="mt-6 text-dense text-fg-muted">
          {hasProfile ? (
            'Your investor profile is set, so checks use your own limits.'
          ) : (
            <>
              Checks assume a Balanced investor until you{' '}
              <Link to="/profile" className="font-medium text-accent hover:underline">
                answer a few questions
              </Link>
              .
            </>
          )}
        </p>
      </div>
      <ul className="divide-y divide-line border-y border-line">
        {paths.map((p) => (
          <li key={p.title}>
            <Link to={p.to} className="group flex items-start gap-5 py-7">
              {p.to === '/advisor' ? (
                <AdvisorIcon aria-hidden className="mt-1 size-7 shrink-0 text-accent" />
              ) : (
                <PortfoliosIcon aria-hidden filled className="mt-1 size-7 shrink-0 text-accent [--knock:var(--bg)]" />
              )}
              <span className="flex-1">
                <span className="block font-display text-[1.75rem] leading-tight text-fg group-hover:text-accent">{p.title}</span>
                <span className="mt-1 block text-body-sm text-fg-muted">{p.text}</span>
                <span className="mt-3 inline-flex items-center gap-1.5 text-dense font-semibold text-accent">
                  {p.cta} <ArrowRight aria-hidden className="size-4 transition-transform group-hover:translate-x-0.5" />
                </span>
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  )
}

function HomePage() {
  const { session } = Route.useRouteContext()
  const portfolios = useQuery(portfoliosQuery)
  const profile = useQuery(profileQuery)
  const name = session.user.display_name?.split(' ')[0]
  const list = portfolios.data ?? []
  const [chosen, setChosen] = useState<string | null>(null)
  const byPending = [...list].sort((a, b) => b.pending_proposals - a.pending_proposals)
  const featured = list.find((p) => p.id === chosen) ?? byPending[0]

  return (
    <div className="space-y-12 sm:space-y-14">
      <header className="flex flex-col gap-5 lg:flex-row lg:items-end lg:justify-between">
        <div>
          <p className="text-dense text-fg-subtle">{today()}</p>
          <h1 className="mt-1 font-display text-[2.25rem] leading-none sm:text-[2.75rem]">
            {greeting()}
            {name ? `, ${name}` : ''}.
          </h1>
        </div>
        {list.length > 0 ? (
          <nav aria-label="Your portfolios" className="scrollbar-none -mx-4 overflow-x-auto px-4 sm:mx-0 sm:px-0">
            <ul className="flex w-max items-center gap-1 rounded-full bg-surface-2 p-1">
              {list.map((p) => (
                <li key={p.id}>
                  <button
                    type="button"
                    aria-pressed={p.id === featured?.id}
                    onClick={() => setChosen(p.id)}
                    className={cn(
                      'h-9 rounded-full px-4 text-dense font-medium whitespace-nowrap transition-colors',
                      p.id === featured?.id ? 'bg-surface text-fg shadow-[0_1px_2px_rgb(15_23_51/0.12)]' : 'text-fg-muted hover:text-fg',
                    )}
                  >
                    {p.name}
                  </button>
                </li>
              ))}
              <li>
                <Link
                  to="/portfolios/new"
                  aria-label="New portfolio"
                  className="flex size-9 items-center justify-center rounded-full text-fg-muted hover:bg-surface hover:text-accent"
                >
                  <Plus aria-hidden className="size-4" />
                </Link>
              </li>
            </ul>
          </nav>
        ) : null}
      </header>

      {portfolios.isPending ? <Skeleton className="h-72 w-full" /> : null}
      {portfolios.isError ? <ErrorState error={portfolios.error} title="Couldn't load your portfolios" /> : null}

      {portfolios.data && list.length === 0 ? <FirstPortfolio hasProfile={!!profile.data} /> : null}

      {featured ? (
        <>
          <PortfolioHero key={featured.id} p={featured} profileSet={!!profile.data} />
          <Ledger key={`l-${featured.id}`} p={featured} />
        </>
      ) : null}

      <MarketBand />
    </div>
  )
}
