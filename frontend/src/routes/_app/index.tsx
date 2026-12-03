import { useQuery } from '@tanstack/react-query'
import { Link, createFileRoute } from '@tanstack/react-router'
import { ArrowRight, Check } from 'lucide-react'
import { QuantaraMark } from '@/components/brand/mark'
import { formatMetricValue } from '@/components/data/metric'
import { AlertsPanel } from '@/components/investor/alerts'
import { AllocationCard, SeverityChip, ValueCard, topInsight } from '@/components/investor/portfolio-summary'
import { ErrorState } from '@/components/states/states'
import { Button } from '@/components/ui/button'
import { Panel, Skeleton } from '@/components/ui/primitives'
import { cn } from '@/lib/cn'
import {
  alertsQuery,
  instrumentsQuery,
  portfoliosQuery,
  profileQuery,
  riskQuery,
  type PortfolioOut,
} from '@/lib/domain'
import { formatPercent } from '@/lib/format'
import { AssetLogo } from '@/components/market/market-bits'

export const Route = createFileRoute('/_app/')({
  component: HomePage,
})

function greeting(d = new Date()) {
  const h = d.getHours()
  return h < 5 ? 'Good evening' : h < 12 ? 'Good morning' : h < 18 ? 'Good afternoon' : 'Good evening'
}

/* ── New investor: onboarding (slide 14 composition) ─────────────────────────────────────── */

function Onboarding({ hasProfile }: { hasProfile: boolean }) {
  const steps = [
    {
      n: '01',
      title: 'Tell Quantara about yourself',
      text: 'A short conversation about your plans and how you feel about losses.',
      to: '/profile',
      cta: hasProfile ? 'Review profile' : 'Start',
      done: hasProfile,
    },
    {
      n: '02',
      title: 'Build a portfolio',
      text: 'Pick investments and how much of each. Quantara checks the mix as you go.',
      to: '/portfolios/new',
      cta: 'Build',
      done: false,
    },
    {
      n: '03',
      title: 'Understand and improve its risks',
      text: 'See hidden risks in plain words and a suitable way to reduce them.',
      to: '/portfolios',
      cta: 'Later',
      done: false,
    },
    {
      n: '04',
      title: 'Ask the advisor',
      text: 'Plain-language answers based on Quantara’s own analysis.',
      to: '/advisor',
      cta: 'Ask',
      done: false,
    },
  ]
  return (
    <section className="relative overflow-hidden rounded-[18px] border border-line bg-surface/50 px-5 pt-10 pb-56 sm:px-10 sm:pb-72">
      <p className="eyebrow">Welcome to Quantara</p>
      <h2 className="mt-4 max-w-3xl font-display text-[2.75rem] leading-[0.98] sm:text-[4rem]">
        Better decisions begin <em className="display-em">with understanding.</em>
      </h2>
      <p className="mt-5 max-w-2xl text-[1.0625rem] text-fg-muted">
        Quantara helps you build a portfolio, understand its risks and review a suitable alternative. It explains; you
        decide. It never places trades.
      </p>
      <ol className="relative z-10 mt-9 grid border-t border-rule sm:grid-cols-2 xl:grid-cols-4">
        {steps.map((s, i) => (
          <li
            key={s.n}
            className={cn(
              'flex flex-col gap-2 border-b border-rule py-5 sm:pr-6 xl:border-r xl:pl-5 xl:first:pl-0 xl:last:border-r-0',
              i % 2 === 1 && 'sm:pl-6 xl:pl-5',
            )}
          >
            <span className="figure text-[0.6875rem] text-accent">{s.n}</span>
            <span className="font-display text-[1.45rem] leading-tight">{s.title}</span>
            <span className="text-dense text-fg-muted">{s.text}</span>
            <span className="mt-auto pt-2">
              {s.done ? (
                <span className="inline-flex items-center gap-1.5 text-dense text-positive">
                  <Check aria-hidden className="size-4" /> Done ·{' '}
                  <Link to={s.to} className="text-accent hover:underline">
                    {s.cta}
                  </Link>
                </span>
              ) : (
                <Button size="sm" variant={i === (hasProfile ? 1 : 0) ? 'primary' : 'secondary'} asChild>
                  <Link to={s.to}>
                    {s.cta} <ArrowRight aria-hidden />
                  </Link>
                </Button>
              )}
            </span>
          </li>
        ))}
      </ol>
      <img
        src="/art/forum.webp"
        alt=""
        className="engraving absolute right-0 bottom-0 left-0 h-56 w-full object-cover object-top sm:h-72"
      />
    </section>
  )
}

/* ── Featured portfolio (slide 01 composition) ───────────────────────────────────────────── */

function Featured({ p, profileLabel, openAlerts }: { p: PortfolioOut; profileLabel?: string; openAlerts: number }) {
  const risk = useQuery(riskQuery(p.id, '3Y'))
  const first = topInsight(risk.data?.diagnosis.insights ?? [])
  return (
    <div className="grid gap-4 lg:grid-cols-[minmax(0,0.85fr)_minmax(0,1.15fr)]">
      <ValueCard
        name={p.name}
        notional={p.notional_usd}
        holdings={p.holdings}
        extra={[
          { label: 'Risk profile', value: profileLabel ?? 'Not set' },
          { label: 'Open alerts', value: openAlerts, tone: openAlerts > 0 ? ('negative' as const) : undefined },
        ]}
        footer={
          <>
            <Button size="sm" variant="secondary" asChild>
              <Link to="/portfolios/$portfolioId" params={{ portfolioId: p.id }}>
                Open {p.name}
              </Link>
            </Button>
            {p.pending_proposals > 0 ? (
              <span className="inline-flex h-8 items-center rounded-md bg-negative-weak px-2 text-caption font-semibold text-negative">
                {p.pending_proposals} change{p.pending_proposals === 1 ? '' : 's'} awaiting your approval
              </span>
            ) : null}
          </>
        }
      />
      <AllocationCard name={p.name} holdings={p.holdings} />
      <section className="relative overflow-hidden rounded-[var(--radius-panel)] bg-navy px-5 py-5 text-navy-fg sm:px-7 sm:py-6 lg:col-span-2">
        <p className="text-caption font-semibold tracking-[0.12em] uppercase opacity-70">Risk insight</p>
        {risk.isPending ? (
          <Skeleton className="mt-3 h-14 w-2/3 bg-white/10" />
        ) : risk.isError ? (
          <p className="mt-2 text-body-sm opacity-80">The risk review could not be loaded right now.</p>
        ) : !risk.data.analytics.available ? (
          <p className="mt-2 max-w-2xl text-body-sm opacity-85">{risk.data.analytics.unavailable_reason}</p>
        ) : first ? (
          <div className="mt-2 flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
            <div className="max-w-2xl">
              <p className="flex flex-wrap items-center gap-3 font-display text-[2rem] leading-tight">
                {first.title}
                <SeverityChip severity={first.severity} onDark />
              </p>
              <p className="mt-1.5 text-body-sm opacity-85">{first.text}</p>
            </div>
            <Button className="shrink-0 bg-[#FAF7EF] text-[#172A80] hover:bg-white" asChild>
              <Link to="/portfolios/$portfolioId/improve" params={{ portfolioId: p.id }}>
                Review a better-fitting mix <ArrowRight aria-hidden />
              </Link>
            </Button>
          </div>
        ) : (
          <div className="mt-2 flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
            <div>
              <p className="font-display text-[2rem] leading-tight">No risks above your limits</p>
              <p className="mt-1 text-body-sm opacity-85">
                Typical yearly swing {formatMetricValue(risk.data.analytics.volatility)} over the past three years.
              </p>
            </div>
            <Button className="shrink-0 bg-[#FAF7EF] text-[#172A80] hover:bg-white" asChild>
              <Link to="/portfolios/$portfolioId" params={{ portfolioId: p.id }}>
                See the full review <ArrowRight aria-hidden />
              </Link>
            </Button>
          </div>
        )}
      </section>
    </div>
  )
}

function OtherPortfolios({ list }: { list: PortfolioOut[] }) {
  if (list.length === 0) return null
  return (
    <section aria-labelledby="others-title">
      <h2 id="others-title" className="border-b border-rule pb-2 font-display text-[1.6rem] leading-none">
        Your other portfolios
      </h2>
      <ul className="divide-y divide-line">
        {list.map((p) => (
          <li key={p.id}>
            <Link to="/portfolios/$portfolioId" params={{ portfolioId: p.id }} className="flex items-center gap-3 py-3 hover:text-accent">
              <span className="min-w-0 flex-1">
                <span className="block truncate text-[0.9375rem] font-semibold">{p.name}</span>
                <span className="figure block truncate text-caption text-fg-subtle">
                  {p.holdings
                    .slice(0, 4)
                    .map((h) => `${h.symbol} ${formatPercent(h.weight, { dp: 0 })}`)
                    .join(' · ') || 'No approved holdings yet'}
                </span>
              </span>
              <ArrowRight aria-hidden className="size-4 text-fg-subtle" />
            </Link>
          </li>
        ))}
      </ul>
    </section>
  )
}

function Watchlist() {
  const q = useQuery(instrumentsQuery({ watchlist: true }))
  return (
    <section aria-labelledby="watch-title">
      <div className="flex items-end justify-between border-b border-rule pb-2">
        <h2 id="watch-title" className="font-display text-[1.6rem] leading-none">
          Watchlist
        </h2>
        <Link to="/markets" className="text-dense text-accent hover:underline">
          Markets
        </Link>
      </div>
      {q.isPending ? <Skeleton className="mt-3 h-16" /> : null}
      {q.isError ? <ErrorState error={q.error} title="Couldn't load your watchlist" className="mt-3" /> : null}
      {q.data && q.data.length === 0 ? (
        <p className="py-4 text-dense text-fg-muted">Follow investments from Markets to see them here.</p>
      ) : null}
      <ul className="divide-y divide-line">
        {(q.data ?? []).map((i) => (
          <li key={i.symbol}>
            <Link to="/markets/asset" search={{ symbol: i.symbol }} className="flex items-center gap-3 py-2.5 hover:text-accent">
              <AssetLogo item={i} size="sm" />
              <span className="min-w-0 flex-1">
                <span className="figure block text-dense font-semibold text-fg">{i.symbol}</span>
                <span className="block truncate text-caption text-fg-muted">{i.name}</span>
              </span>
              {i.has_data ? (
                <span
                  className={cn(
                    'figure text-dense',
                    (i.change_1d.value ?? 0) > 0 ? 'text-positive' : (i.change_1d.value ?? 0) < 0 ? 'text-negative' : 'text-fg-muted',
                  )}
                >
                  {formatMetricValue(i.change_1d, { signed: true })}
                </span>
              ) : (
                <span className="text-caption text-fg-subtle">No prices yet</span>
              )}
            </Link>
          </li>
        ))}
      </ul>
    </section>
  )
}

function AdvisorPrompt({ portfolioId }: { portfolioId?: string }) {
  return (
    <Link
      to="/advisor"
      search={portfolioId ? { portfolio: portfolioId } : {}}
      className="group block rounded-[var(--radius-panel)] border border-line bg-surface p-5 shadow-[var(--shadow-overlay)] hover:border-accent"
    >
      <p className="flex items-center gap-2 text-caption font-semibold tracking-[0.1em] text-fg-subtle uppercase">
        <QuantaraMark className="size-4" title="" /> Quantara advisor
      </p>
      <p className="mt-3 ml-auto w-fit rounded-xl bg-accent px-3 py-2 text-dense text-accent-fg">Why is my portfolio risky?</p>
      <p className="mt-2 text-dense text-fg-muted group-hover:text-fg">
        Ask in your own words. Answers use Quantara’s analysis, and every number is checked.
      </p>
    </Link>
  )
}

function HomePage() {
  const { session } = Route.useRouteContext()
  const portfolios = useQuery(portfoliosQuery)
  const profile = useQuery(profileQuery)
  const alerts = useQuery(alertsQuery)
  const name = session.user.display_name?.split(' ')[0]
  const list = portfolios.data ?? []
  const featured = [...list].sort((a, b) => b.pending_proposals - a.pending_proposals)[0]
  const openFor = (id: string) => (alerts.data ?? []).filter((a) => a.status === 'open' && a.portfolio_id === id).length

  return (
    <>
      <div className="mb-7 flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="mb-2 text-dense text-fg-subtle">Home</p>
          <h1 className="font-display text-[2.25rem] leading-none sm:text-[2.75rem]">
            {greeting()}
            {name ? `, ${name}` : ''}
          </h1>
        </div>
      </div>

      {portfolios.isPending ? <Skeleton className="h-72 w-full" /> : null}
      {portfolios.isError ? <ErrorState error={portfolios.error} title="Couldn't load your portfolios" /> : null}

      {portfolios.data && list.length === 0 ? <Onboarding hasProfile={!!profile.data} /> : null}

      {featured ? (
        <div className="grid gap-10 xl:grid-cols-[minmax(0,1fr)_22rem]">
          <div className="space-y-10">
            <Featured p={featured} profileLabel={profile.data?.profile_label} openAlerts={openFor(featured.id)} />
            <AlertsPanel />
          </div>
          <div className="space-y-10">
            <AdvisorPrompt portfolioId={featured.id} />
            <OtherPortfolios list={list.filter((p) => p.id !== featured.id)} />
            <Watchlist />
            {!profile.data && profile.isSuccess ? (
              <Panel className="p-5">
                <p className="font-display text-[1.4rem] leading-tight">Tell Quantara about yourself</p>
                <p className="mt-1 text-dense text-fg-muted">
                  Your profile decides which risks matter. Until then Quantara assumes a Balanced profile.
                </p>
                <Button size="sm" variant="primary" asChild className="mt-3">
                  <Link to="/profile">Start</Link>
                </Button>
              </Panel>
            ) : null}
          </div>
        </div>
      ) : null}
    </>
  )
}
