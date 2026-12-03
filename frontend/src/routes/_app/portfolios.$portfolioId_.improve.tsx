import { useQuery } from '@tanstack/react-query'
import { Link, createFileRoute, useNavigate } from '@tanstack/react-router'
import { ArrowLeft, Plus, Search, TriangleAlert, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { FrontierChart } from '@/components/charts/frontier-chart'
import { DataNotice } from '@/components/data/data-status'
import { MixComparison } from '@/components/investor/mix-comparison'
import { RiskInsights, dataIssues } from '@/components/investor/risk-insights'
import { EmptyState, ErrorState, PageHeader } from '@/components/states/states'
import { Button } from '@/components/ui/button'
import { Badge, Panel, PanelHeader, Skeleton } from '@/components/ui/primitives'
import { isLabUser } from '@/lib/access'
import { cn } from '@/lib/cn'
import {
  instrumentsQuery,
  portfolioQuery,
  useOptimize,
  useProposeChange,
  type Alternative,
  type OptimizationView,
  type OptimizeIn,
} from '@/lib/domain'
import { formatIsoDate, formatPercent } from '@/lib/format'
import { sessionQuery } from '@/lib/queries'

export const Route = createFileRoute('/_app/portfolios/$portfolioId_/improve')({
  component: ImprovePage,
})

type Goal = OptimizeIn['goal']

const GOAL_CHOICES: Array<{ value: Goal; title: string; text: string }> = [
  { value: 'fit', title: 'Best fit for my profile', text: 'Balance growth and ups and downs the way your profile suggests.' },
  { value: 'safer', title: 'Fewer ups and downs', text: 'The steadiest mix within your limits.' },
  { value: 'efficient', title: 'Most return for the risk', text: 'The best past return for each unit of risk taken.' },
]

const SOURCE_LABEL: Record<string, string> = { profile: 'Your profile', you: 'Your choice', system: 'Always' }

function AddCandidate({ onAdd, exclude }: { onAdd: (symbol: string) => void; exclude: Set<string> }) {
  const [text, setText] = useState('')
  const [debounced, setDebounced] = useState('')
  useEffect(() => {
    const t = setTimeout(() => setDebounced(text), 200)
    return () => clearTimeout(t)
  }, [text])
  const q = useQuery({ ...instrumentsQuery({ q: debounced }), enabled: debounced.length > 0 })
  const results = (q.data ?? []).filter((i) => !exclude.has(i.symbol)).slice(0, 6)
  return (
    <div>
      <label className="relative block">
        <span className="sr-only">Also consider another investment</span>
        <Search aria-hidden className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-fg-subtle" />
        <input
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="Also consider: search by name or symbol"
          className="h-10 w-full rounded-[var(--radius-control)] border border-line bg-surface pr-3 pl-9 text-body-sm text-fg placeholder:text-fg-subtle"
        />
      </label>
      {debounced && results.length > 0 ? (
        <ul aria-label="Search results" className="mt-1 divide-y divide-line rounded-[var(--radius-control)] border border-line bg-surface">
          {results.map((i) => (
            <li key={i.symbol}>
              <button
                type="button"
                className="flex w-full items-center gap-3 px-3 py-2 text-left hover:bg-surface-2"
                onClick={() => {
                  onAdd(i.symbol)
                  setText('')
                }}
              >
                <Plus aria-hidden className="size-4 text-accent" />
                <span className="figure text-dense font-semibold text-fg">{i.symbol}</span>
                <span className="min-w-0 flex-1 truncate text-dense text-fg-muted">{i.name}</span>
                {!i.has_data ? <span className="text-caption text-fg-subtle">no prices yet</span> : null}
              </button>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  )
}

function ConflictPanel({ view }: { view: OptimizationView }) {
  const c = view.conflict
  if (!c) return null
  return (
    <Panel className="border-warning">
      <div className="flex gap-3 px-5 py-4">
        <TriangleAlert aria-hidden className="mt-0.5 size-5 shrink-0 text-warning" />
        <div className="min-w-0 space-y-3">
          <div>
            <h2 className="text-body font-medium text-fg">These limits can't all be met</h2>
            <p className="text-dense text-fg-muted">{c.message}</p>
          </div>
          {c.quick.length ? (
            <ul className="list-disc space-y-1 pl-5 text-dense text-fg">
              {c.quick.map((q) => (
                <li key={q}>{q}</li>
              ))}
            </ul>
          ) : null}
          {c.conflict.length ? (
            <div>
              <p className="text-dense font-medium text-fg">The limits that clash</p>
              <ul className="mt-1 space-y-1 text-dense">
                {c.conflict.map((x) => (
                  <li key={x.id} className="flex flex-wrap items-center gap-2">
                    <span className="text-fg">{x.label}</span>
                    <Badge tone="neutral">{SOURCE_LABEL[x.source] ?? x.source}</Badge>
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
          {c.relaxations.length ? (
            <div>
              <p className="text-dense font-medium text-fg">Smallest changes that would work</p>
              <ul className="mt-1 space-y-1 text-dense">
                {c.relaxations.map((r) => (
                  <li key={r.constraint_id} className="text-fg">
                    {r.text}
                    {r.source === 'profile' ? ' (this goes beyond your profile’s limits)' : ''}
                    {!r.sufficient ? <span className="text-fg-muted"> — not enough on its own</span> : null}
                  </li>
                ))}
              </ul>
              <p className="mt-2 text-caption text-fg-subtle">Quantara never changes a limit for you.</p>
            </div>
          ) : null}
        </div>
      </div>
    </Panel>
  )
}

function TechnicalDetails({ view }: { view: OptimizationView }) {
  const e = view.estimates
  return (
    <Panel>
      <PanelHeader title="Technical details" description="Visible to the technical team only." />
      <div className="space-y-5 p-5 text-dense">
        {view.frontier.length ? <FrontierChart view={view} /> : null}
        {e ? (
          <dl className="grid grid-cols-2 gap-x-4 gap-y-2 sm:grid-cols-4">
            {[
              ['Means', `${e.mean_method}${e.shrinkage_mean != null ? ` (c = ${e.shrinkage_mean.toFixed(3)})` : ''}`],
              ['Covariance', `${e.cov_method}${e.shrinkage_cov != null ? ` (δ = ${e.shrinkage_cov.toFixed(3)})` : ''}`],
              ['Observations', `${e.observations} at ${e.periods_per_year}/yr`],
              ['Risk-free rate', formatPercent(e.risk_free, { dp: 2 })],
              ['Tangency share y*', view.tangency_share != null ? formatPercent(view.tangency_share, { dp: 1 }) : '—'],
              ['Clipped eigenvalues', String(e.clipped_eigenvalues)],
            ].map(([k, v]) => (
              <div key={k}>
                <dt className="text-fg-muted">{k}</dt>
                <dd className="figure text-fg">{v}</dd>
              </div>
            ))}
          </dl>
        ) : null}
        {view.stage_a ? (
          <div>
            <p className="font-medium text-fg">Stage A: allocation CSP ({view.stage_a.algorithm})</p>
            <p className="text-fg-muted">
              {view.stage_a.status} · {view.stage_a.message} Support: {view.stage_a.support.join(', ') || '—'}
            </p>
            <p className="font-mono text-caption text-fg-subtle">
              {Object.entries(view.stage_a.counters)
                .map(([k, v]) => `${k}=${v}`)
                .join(' · ')}
            </p>
          </div>
        ) : null}
        <div className="overflow-x-auto">
          <table className="w-full text-left" aria-label="Solver diagnostics">
            <thead className="text-fg-muted">
              <tr>
                <th className="py-1 pr-3 font-medium">Problem</th>
                <th className="py-1 pr-3 font-medium">Status</th>
                <th className="py-1 pr-3 font-medium">Time</th>
                <th className="py-1 pr-3 font-medium">Iter.</th>
                <th className="py-1 font-medium">Active constraints (shadow price)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line figure">
              {view.solvers.map((s) => (
                <tr key={s.key}>
                  <td className="py-1 pr-3">
                    {s.problem} {s.key}
                  </td>
                  <td className="py-1 pr-3">{s.status}</td>
                  <td className="py-1 pr-3">{s.solve_time_ms != null ? `${s.solve_time_ms.toFixed(1)} ms` : '—'}</td>
                  <td className="py-1 pr-3">{s.iterations ?? '—'}</td>
                  <td className="py-1">{s.active.map((a) => `${a.id} (${a.shadow_price.toFixed(3)})`).join(', ') || '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="text-caption text-fg-subtle">Recorded as decision record {view.record_id ?? '—'}.</p>
      </div>
    </Panel>
  )
}

function ImprovePage() {
  const { portfolioId } = Route.useParams()
  const navigate = useNavigate()
  const portfolio = useQuery(portfolioQuery(portfolioId))
  const session = useQuery(sessionQuery)
  const run = useOptimize(portfolioId)
  const propose = useProposeChange(portfolioId)
  const [goal, setGoal] = useState<Goal>('fit')
  const [add, setAdd] = useState<string[]>([])
  const [keep, setKeep] = useState<string[]>([])
  const [exclude, setExclude] = useState<string[]>([])
  const [maxHoldings, setMaxHoldings] = useState('')
  const [minPosition, setMinPosition] = useState('')
  const [maxMove, setMaxMove] = useState('')

  if (portfolio.isError) return <ErrorState error={portfolio.error} title="Couldn't load this portfolio" />
  if (!portfolio.data) return <Skeleton className="h-96 w-full" />
  const p = portfolio.data
  const considered = [...p.holdings.map((h) => h.symbol), ...add]
  const num = (s: string) => (s.trim() === '' ? null : Number(s.replace(',', '.')))
  const toggle = (list: string[], set: (v: string[]) => void, sym: string) =>
    set(list.includes(sym) ? list.filter((x) => x !== sym) : [...list, sym])

  const compare = () => {
    const mh = num(maxHoldings)
    const mp = num(minPosition)
    const mm = num(maxMove)
    run.mutate({
      goal,
      add,
      keep,
      exclude,
      max_holdings: mh && mh > 0 ? Math.round(mh) : null,
      min_position: mp && mp > 0 ? mp / 100 : null,
      max_turnover: mm && mm > 0 ? mm / 100 : null,
    })
  }

  const use = (alt: Alternative, view: OptimizationView) => {
    const holdings = alt.weights.filter((w) => w.weight > 0).map((w) => ({ symbol: w.symbol, weight: w.weight }))
    const window = view.start && view.end ? ` (estimates from ${formatIsoDate(view.start)} to ${formatIsoDate(view.end)})` : ''
    propose.mutate(
      { holdings, summary: `Suggested by Quantara: ${alt.title}${window}.` },
      { onSuccess: () => void navigate({ to: '/portfolios/$portfolioId', params: { portfolioId } }) },
    )
  }

  const view = run.data
  return (
    <>
      <PageHeader
        eyebrow={
          <Link
            to="/portfolios/$portfolioId"
            params={{ portfolioId }}
            className="inline-flex items-center gap-1 text-dense text-fg-muted hover:text-fg"
          >
            <ArrowLeft aria-hidden className="size-3.5" /> Back to {p.name}
          </Link>
        }
        title="Improve this portfolio"
        description="Quantara compares a few mixes using past prices and your profile's limits. Nothing changes until you review and approve a proposal."
      />
      <div className="space-y-4">
        <Panel>
          <PanelHeader title="What matters most to you?" />
          <div className="grid gap-2 p-5 sm:grid-cols-3">
            {GOAL_CHOICES.map((g) => (
              <button
                key={g.value}
                type="button"
                aria-pressed={goal === g.value}
                onClick={() => setGoal(g.value)}
                className={cn(
                  'rounded-[var(--radius-control)] border px-4 py-3 text-left',
                  goal === g.value ? 'border-accent bg-accent-weak' : 'border-line bg-surface hover:bg-surface-2',
                )}
              >
                <span className="block text-body-sm font-medium text-fg">{g.title}</span>
                <span className="block text-dense text-fg-muted">{g.text}</span>
              </button>
            ))}
          </div>
          <details className="border-t border-line px-5 py-3">
            <summary className="cursor-pointer text-body-sm text-fg">More options</summary>
            <div className="mt-4 grid gap-5 lg:grid-cols-2">
              <div className="space-y-3">
                <AddCandidate exclude={new Set(considered)} onAdd={(s) => setAdd((a) => [...a, s])} />
                <ul className="divide-y divide-line rounded-[var(--radius-control)] border border-line" aria-label="Investments considered">
                  {considered.map((sym) => (
                    <li key={sym} className="flex flex-wrap items-center gap-3 px-3 py-2 text-dense">
                      <span className="min-w-0 flex-1 figure font-semibold text-fg">{sym}</span>
                      <label className="inline-flex items-center gap-1.5 text-fg-muted">
                        <input
                          type="checkbox"
                          checked={keep.includes(sym)}
                          disabled={exclude.includes(sym) || add.includes(sym)}
                          onChange={() => toggle(keep, setKeep, sym)}
                        />
                        Keep as is
                      </label>
                      <label className="inline-flex items-center gap-1.5 text-fg-muted">
                        <input
                          type="checkbox"
                          checked={exclude.includes(sym)}
                          disabled={keep.includes(sym)}
                          onChange={() => toggle(exclude, setExclude, sym)}
                        />
                        Leave out
                      </label>
                      {add.includes(sym) ? (
                        <Button size="icon-sm" variant="ghost" aria-label={`Stop considering ${sym}`} onClick={() => setAdd((a) => a.filter((x) => x !== sym))}>
                          <X aria-hidden />
                        </Button>
                      ) : null}
                    </li>
                  ))}
                </ul>
              </div>
              <div className="grid gap-3 sm:grid-cols-3 lg:grid-cols-1">
                {[
                  ['At most this many investments', maxHoldings, setMaxHoldings, 'e.g. 5'],
                  ['Each investment at least (%)', minPosition, setMinPosition, 'e.g. 5'],
                  ['Move at most (% of the portfolio)', maxMove, setMaxMove, 'e.g. 20'],
                ].map(([label, value, set, ph]) => (
                  <label key={label as string} className="block">
                    <span className="text-dense text-fg-muted">{label as string}</span>
                    <input
                      inputMode="decimal"
                      value={value as string}
                      placeholder={ph as string}
                      onChange={(e) => (set as (v: string) => void)(e.target.value)}
                      className="mt-1 h-10 w-full rounded-[var(--radius-control)] border border-line bg-surface px-3 text-body-sm text-fg"
                    />
                  </label>
                ))}
              </div>
            </div>
          </details>
          <div className="flex justify-end border-t border-line px-5 py-3">
            <Button variant="primary" disabled={run.isPending} onClick={compare}>
              {run.isPending ? 'Comparing…' : 'Compare options'}
            </Button>
          </div>
        </Panel>

        <div aria-live="polite" className="space-y-4">
          {run.isError ? <ErrorState error={run.error} title="Couldn't compare options" /> : null}
          {propose.isError ? <ErrorState error={propose.error} title="Couldn't prepare the proposal" /> : null}
          {view && !view.available ? (
            <Panel>
              <EmptyState icon={TriangleAlert} title="Not enough data to compare yet">
                {view.unavailable_reason}
              </EmptyState>
            </Panel>
          ) : null}
          {view && view.available ? (
            <>
              <p className="text-dense text-fg-muted">
                Based on prices from {view.start ? formatIsoDate(view.start) : '—'} to {view.end ? formatIsoDate(view.end) : '—'}, for a{' '}
                <strong className="font-medium text-fg">{view.profile_label}</strong> investor
                {view.profile_assumed ? (
                  <>
                    {' '}
                    (assumed —{' '}
                    <Link to="/profile" className="text-accent underline">
                      complete your profile
                    </Link>
                    )
                  </>
                ) : null}
                .
              </p>
              <ConflictPanel view={view} />
              {[...view.notes, ...view.skipped.map((s) => `${s.symbol} was not considered: ${s.reason}`)].length ? (
                <DataNotice
                  issues={[
                    ...view.notes.map((n, i) => ({ key: `note-${i}`, title: 'Note', text: n })),
                    ...view.skipped.map((s) => ({ key: `skip-${s.symbol}`, title: `${s.symbol} not considered`, text: s.reason })),
                    ...(view.risk ? dataIssues(view.risk) : []),
                  ]}
                />
              ) : view.risk ? (
                <DataNotice issues={dataIssues(view.risk)} />
              ) : null}
              <MixComparison key={view.record_id ?? 'v'} view={view} busy={propose.isPending} onUse={(alt) => use(alt, view)} />
              {view.risk ? (
                <Panel>
                  <PanelHeader title="Risk check of the suggested mix" description="Quantara's rule checks run on the suggested alternative." />
                  <RiskInsights diagnosis={view.risk} />
                </Panel>
              ) : null}
              <Panel>
                <PanelHeader title="Requirements respected" description="Every suggested mix stays within these limits." />
                <ul className="divide-y divide-line">
                  {view.constraints.map((c) => (
                    <li key={c.id} className="flex flex-wrap items-center justify-between gap-2 px-5 py-2 text-dense">
                      <span className="text-fg">{c.label}</span>
                      <Badge tone="neutral">{SOURCE_LABEL[c.source] ?? c.source}</Badge>
                    </li>
                  ))}
                </ul>
                <ul className="list-disc space-y-1 border-t border-line py-3 pr-5 pl-10 text-caption text-fg-subtle">
                  {view.assumptions.map((a) => (
                    <li key={a}>{a}</li>
                  ))}
                </ul>
              </Panel>
              {isLabUser(session.data) ? <TechnicalDetails view={view} /> : null}
            </>
          ) : null}
        </div>
      </div>
    </>
  )
}
