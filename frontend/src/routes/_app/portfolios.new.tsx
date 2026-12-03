import { useQuery } from '@tanstack/react-query'
import { Link, createFileRoute, useNavigate } from '@tanstack/react-router'
import { ArrowLeft, Plus, Scale, Search, Trash2 } from 'lucide-react'
import { useEffect, useMemo, useState, type ReactNode } from 'react'
import { Metric } from '@/components/data/metric'
import { AllocationDonut } from '@/components/investor/allocation'
import { DataNotice } from '@/components/data/data-status'
import { AllocationBar } from '@/components/investor/allocation'
import { RiskInsights, dataIssues } from '@/components/investor/risk-insights'
import { AssetLogo } from '@/components/market/market-bits'
import { EmptyState, ErrorState, PageHeader } from '@/components/states/states'
import { Button } from '@/components/ui/button'
import { Panel, PanelHeader, Skeleton } from '@/components/ui/primitives'
import { cn } from '@/lib/cn'
import {
  GOALS,
  instrumentsQuery,
  portfolioQuery,
  useCreatePortfolio,
  useProposeChange,
  useRiskPreview,
  type HoldingIn,
} from '@/lib/domain'
import { formatPercent } from '@/lib/format'
import { evenPercents, parsePercent } from '@/lib/weights'

export const Route = createFileRoute('/_app/portfolios/new')({
  validateSearch: (s: Record<string, unknown>): { edit?: string; starter?: number } => {
    const n = Number(s.starter)
    return {
      edit: typeof s.edit === 'string' && s.edit ? s.edit : undefined,
      starter: Number.isInteger(n) && n >= 0 && n < STARTERS.length ? n : undefined,
    }
  },
  component: BuilderPage,
})

interface Row {
  symbol: string
  name: string
  pct: string
  type?: string
  asset_class?: string
  sector?: string | null
}

const toNumber = parsePercent

/** Example starting points for beginners. Not recommendations: Quantara checks any mix against
 * the investor's profile before it is saved. Weights are percentages chosen by hand. */
const STARTERS: Array<{ title: string; text: string; mix: Array<[string, number]> }> = [
  { title: 'Simple three-fund mix', text: 'US stocks, international stocks and bonds.', mix: [['VTI', 60], ['VEA', 20], ['AGG', 20]] },
  { title: 'Steadier mix', text: 'Mostly bonds and cash, some stocks.', mix: [['AGG', 45], ['SHY', 20], ['VTI', 25], ['CASH', 10]] },
  { title: 'Growth mix', text: 'Mostly stocks, a little gold and bonds.', mix: [['VTI', 55], ['VEA', 15], ['QQQ', 15], ['AGG', 10], ['GLD', 5]] },
]

function Step({ n, title, children }: { n: string; title: string; children?: ReactNode }) {
  return (
    <div className="mb-3 flex items-baseline gap-3 border-b border-line pb-2">
      <span className="figure text-caption text-accent">{n}</span>
      <h2 className="section-title">{title}</h2>
      {children ? <div className="ml-auto">{children}</div> : null}
    </div>
  )
}

function spreadEvenly(rows: Row[]): Row[] {
  const pcts = evenPercents(rows.length)
  return rows.map((r, i) => ({ ...r, pct: String(pcts[i]) }))
}

function AddInvestment({ onAdd, exclude }: { onAdd: (r: Row) => void; exclude: Set<string> }) {
  const [text, setText] = useState('')
  const [debounced, setDebounced] = useState('')
  useEffect(() => {
    const t = setTimeout(() => setDebounced(text), 200)
    return () => clearTimeout(t)
  }, [text])
  const q = useQuery({ ...instrumentsQuery({ q: debounced }), enabled: debounced.length > 0 })
  const results = (q.data ?? []).filter((i) => !exclude.has(i.symbol)).slice(0, 8)
  return (
    <div className="relative">
      <label className="relative block">
        <span className="sr-only">Add an investment</span>
        <Search aria-hidden className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-fg-subtle" />
        <input
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="Add an investment: search by name or symbol, or type cash"
          className="h-10 w-full rounded-[var(--radius-control)] border border-line bg-surface pr-3 pl-9 text-body-sm text-fg placeholder:text-fg-subtle"
        />
      </label>
      {debounced && results.length > 0 ? (
        <ul className="mt-1 divide-y divide-line rounded-[var(--radius-control)] border border-line bg-surface" aria-label="Search results">
          {results.map((i) => (
            <li key={i.symbol}>
              <button
                type="button"
                className="flex w-full items-center gap-3 px-3 py-2 text-left hover:bg-surface-2"
                onClick={() => {
                  onAdd({ symbol: i.symbol, name: i.name, pct: '', type: i.type, asset_class: i.asset_class, sector: i.sector })
                  setText('')
                }}
              >
                <AssetLogo item={i} size="sm" />
                <span className="figure text-dense font-semibold text-fg">{i.symbol}</span>
                <span className="min-w-0 flex-1 truncate text-dense text-fg-muted">{i.name}</span>
                {!i.has_data ? <span className="text-caption text-fg-subtle">no prices yet</span> : null}
                <Plus aria-hidden className="size-4 shrink-0 text-accent" />
              </button>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  )
}

function BuilderPage() {
  const { edit, starter } = Route.useSearch()
  const existing = useQuery({ ...portfolioQuery(edit ?? ''), enabled: !!edit })
  if (edit && existing.isError) return <ErrorState error={existing.error} title="Couldn't load this portfolio" />
  if (edit && !existing.data) return <Skeleton className="h-96 w-full" />
  const initial: Row[] = existing.data
    ? existing.data.holdings.map((h) => ({ symbol: h.symbol, name: h.name, pct: String(Math.round(h.weight * 10000) / 100) }))
    : []
  const example = !edit && starter !== undefined ? STARTERS[starter] : undefined
  const rows0 = example ? example.mix.map(([sym, w]) => ({ symbol: sym, name: sym, pct: String(w) })) : initial
  return <Builder key={edit ?? `new-${starter ?? ''}`} edit={edit} initialRows={rows0} example={example?.title} />
}

function Builder({ edit, initialRows, example }: { edit?: string; initialRows: Row[]; example?: string }) {
  const navigate = useNavigate()
  const [name, setName] = useState('My portfolio')
  const [goal, setGoal] = useState('grow')
  const [amount, setAmount] = useState('')
  const [rows, setRows] = useState<Row[]>(initialRows)
  const catalogue = useQuery(instrumentsQuery({}))
  const nameOf = (sym: string) => catalogue.data?.find((i) => i.symbol === sym)?.name ?? sym
  const preview = useRiskPreview()
  const create = useCreatePortfolio()
  const propose = useProposeChange(edit ?? '')

  const total = useMemo(() => rows.reduce((s, r) => s + (toNumber(r.pct) || 0), 0), [rows])
  const invalid = rows.some((r) => !(toNumber(r.pct) > 0 && toNumber(r.pct) <= 100))
  const balanced = Math.abs(total - 100) < 0.005
  const ready = rows.length > 0 && !invalid && balanced
  const holdings: HoldingIn[] = rows.map((r) => ({ symbol: r.symbol, weight: toNumber(r.pct) / 100 }))
  const submitting = create.isPending || propose.isPending
  const submitError = create.error ?? propose.error

  const submit = () => {
    if (edit) {
      propose.mutate(
        { holdings },
        { onSuccess: () => void navigate({ to: '/portfolios/$portfolioId', params: { portfolioId: edit } }) },
      )
    } else {
      create.mutate(
        { name: name.trim() || 'My portfolio', goal, notional_usd: amount ? toNumber(amount) : null, holdings },
        {
          onSuccess: (pr) => void navigate({ to: '/portfolios/$portfolioId', params: { portfolioId: pr.portfolio_id } }),
        },
      )
    }
  }

  return (
    <>
      <PageHeader
        eyebrow={
          <Link
            to={edit ? '/portfolios/$portfolioId' : '/portfolios'}
            params={edit ? { portfolioId: edit } : undefined}
            className="inline-flex items-center gap-1 text-dense text-fg-muted hover:text-fg"
          >
            <ArrowLeft aria-hidden className="size-3.5" /> {edit ? 'Back to portfolio' : 'Portfolios'}
          </Link>
        }
        title={edit ? 'Change holdings' : 'New portfolio'}
        description="Choose investments and how much of the portfolio each should be. You'll review the plan before anything is saved as your portfolio."
      />
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <div className="min-w-0 space-y-4">
          {!edit ? (
            <section className="min-w-0">
            <Step n="01" title="Name your portfolio" />
            <Panel>
              <div className="grid gap-4 p-5 sm:grid-cols-2">
                <label className="block sm:col-span-2">
                  <span className="text-dense text-fg-muted">Name</span>
                  <input
                    value={name}
                    maxLength={80}
                    onChange={(e) => setName(e.target.value)}
                    className="mt-1 h-10 w-full rounded-[var(--radius-control)] border border-line bg-surface px-3 text-body-sm text-fg"
                  />
                </label>
                <label className="block">
                  <span className="text-dense text-fg-muted">Main goal</span>
                  <select
                    value={goal}
                    onChange={(e) => setGoal(e.target.value)}
                    className="mt-1 h-10 w-full rounded-[var(--radius-control)] border border-line bg-surface px-3 text-body-sm text-fg"
                  >
                    {GOALS.map((g) => (
                      <option key={g.value} value={g.value}>
                        {g.label}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="block">
                  <span className="text-dense text-fg-muted">Amount in USD (optional)</span>
                  <input
                    inputMode="decimal"
                    value={amount}
                    onChange={(e) => setAmount(e.target.value)}
                    placeholder="e.g. 10000"
                    className="mt-1 h-10 w-full rounded-[var(--radius-control)] border border-line bg-surface px-3 text-body-sm text-fg"
                  />
                </label>
              </div>
            </Panel>
            </section>
          ) : null}

          <section className="min-w-0">
          <Step n={edit ? '01' : '02'} title="Choose investments">
            {rows.length > 1 ? (
              <Button size="sm" variant="ghost" onClick={() => setRows(spreadEvenly(rows))}>
                <Scale aria-hidden /> Split evenly
              </Button>
            ) : null}
          </Step>
          <Panel>
            <div className="space-y-3 p-5">
              {example && rows.length > 0 ? (
                <p className="rounded-[var(--radius-control)] border border-line bg-surface-2/60 px-3 py-2 text-dense text-fg">
                  <span className="font-semibold">Example starting point: {example}.</span>{' '}
                  <span className="text-fg-muted">Hand-picked to show a typical mix, not a recommendation. Change anything; Quantara checks the result against your profile.</span>
                </p>
              ) : null}
              <p className="text-dense text-fg-muted">Shares are percentages of the whole portfolio and must add up to 100%.</p>
              <AddInvestment
                exclude={new Set(rows.map((r) => r.symbol))}
                onAdd={(r) => setRows((rs) => (rs.length >= 60 ? rs : [...rs, r]))}
              />
              {rows.length > 0 ? (
                <ul className="divide-y divide-line rounded-[var(--radius-control)] border border-line">
                  {rows.map((r, i) => {
                    const bad = r.pct !== '' && !(toNumber(r.pct) > 0 && toNumber(r.pct) <= 100)
                    return (
                      <li key={r.symbol} className="flex items-center gap-3 px-3 py-2">
                        <AssetLogo item={{ ...r, asset_class: r.asset_class ?? (r.symbol === 'CASH' ? 'cash' : 'equity') }} size="sm" />
                        <div className="min-w-0 flex-1">
                          <p className="figure text-dense font-semibold text-fg">{r.symbol}</p>
                          <p className="truncate text-caption text-fg-muted">{r.name}</p>
                        </div>
                        <label className="flex items-center gap-1">
                          <span className="sr-only">Share of {r.symbol} in percent</span>
                          <input
                            inputMode="decimal"
                            value={r.pct}
                            aria-invalid={bad}
                            onChange={(e) => setRows((rs) => rs.map((x, j) => (j === i ? { ...x, pct: e.target.value } : x)))}
                            className={cn(
                              'h-9 w-20 rounded-[var(--radius-control)] border bg-surface px-2 text-right figure text-body-sm text-fg',
                              bad ? 'border-negative' : 'border-line',
                            )}
                          />
                          <span className="text-dense text-fg-muted">%</span>
                        </label>
                        <Button
                          size="icon-sm"
                          variant="ghost"
                          aria-label={`Remove ${r.symbol}`}
                          onClick={() => setRows((rs) => rs.filter((_, j) => j !== i))}
                        >
                          <Trash2 aria-hidden />
                        </Button>
                      </li>
                    )
                  })}
                </ul>
              ) : (
                <div>
                  <p className="text-dense text-fg-muted">
                    Not sure where to start? Pick an example and adjust it. These are starting points, not recommendations:
                    Quantara checks whatever you choose against your profile.
                  </p>
                  <div className="mt-3 grid gap-2 sm:grid-cols-3">
                    {STARTERS.map((st) => (
                      <button
                        key={st.title}
                        type="button"
                        disabled={!catalogue.data}
                        onClick={() => setRows(st.mix.map(([sym, w]) => ({ symbol: sym, name: nameOf(sym), pct: String(w) })))}
                        className="rounded-[var(--radius-control)] border border-line bg-bg px-3 py-3 text-left hover:border-accent hover:bg-accent-weak disabled:opacity-60"
                      >
                        <span className="block text-dense font-semibold text-fg">{st.title}</span>
                        <span className="mt-0.5 block text-caption text-fg-muted">{st.text}</span>
                        <span className="figure mt-2 block text-caption text-accent">
                          {st.mix.map(([sym, w]) => `${sym} ${w}%`).join(' · ')}
                        </span>
                      </button>
                    ))}
                  </div>
                </div>
              )}
              <div className="flex items-center justify-between text-dense">
                <span className="text-fg-muted">Total</span>
                <span className={cn('figure', balanced ? 'text-positive' : 'text-warning')}>
                  {formatPercent(total / 100, { dp: 2 })}
                  {!balanced && rows.length > 0 ? ` · ${total < 100 ? 'add' : 'remove'} ${formatPercent(Math.abs(100 - total) / 100, { dp: 2 })}` : ''}
                </span>
              </div>
              <div className="flex flex-wrap gap-2 pt-1">
                <Button disabled={!ready || preview.isPending} onClick={() => preview.mutate({ holdings })}>
                  Check the risks
                </Button>
                <Button variant="primary" disabled={!ready || submitting} onClick={submit}>
                  {edit ? 'Prepare change for approval' : 'Create and review'}
                </Button>
              </div>
              {submitError ? <ErrorState error={submitError} title="Couldn't save the plan" /> : null}
            </div>
          </Panel>
          </section>
        </div>

        <section className="min-w-0">
        <Step n={edit ? '02' : '03'} title="Check before you commit" />
        <div className="space-y-4">
        {rows.length > 0 && balanced && !invalid ? (
          <Panel className="p-5">
            <p className="eyebrow mb-4">Your mix</p>
            <AllocationDonut
              label="Planned allocation"
              items={rows.map((r) => ({ key: r.symbol, label: r.symbol, sub: r.name, weight: toNumber(r.pct) / 100 }))}
              centre={String(rows.length)}
              centreLabel={rows.length === 1 ? 'holding' : 'holdings'}
            />
          </Panel>
        ) : null}
        <Panel aria-live="polite">
          <PanelHeader title="Risk check" description="How this mix behaved over the last year, and what Quantara's checks found." />
          {preview.isError ? (
            <ErrorState error={preview.error} title="Couldn't check the risks" className="m-4" />
          ) : preview.data ? (
            <>
              <div className="grid grid-cols-2 gap-x-4 gap-y-5 border-b border-line p-5 sm:grid-cols-3">
                <Metric label="Change over the period" metric={preview.data.analytics.period_return} signed />
                <Metric label="Typical yearly swing" metric={preview.data.analytics.volatility} />
                <Metric label="Biggest fall" metric={preview.data.analytics.max_drawdown} />
              </div>
              {preview.data.analytics.by_asset_class.length ? (
                <div className="border-b border-line p-5">
                  <AllocationBar label="By type of investment" items={preview.data.analytics.by_asset_class} />
                </div>
              ) : null}
              <DataNotice issues={dataIssues(preview.data.diagnosis)} className="mx-5 mt-4" />
              <RiskInsights diagnosis={preview.data.diagnosis} />
            </>
          ) : (
            <EmptyState icon={Search} title="Nothing checked yet" art="storm">
              When the shares add up to 100%, choose Check the risks to see how the mix has behaved, using real past prices,
              and whether anything is too much for your profile.
            </EmptyState>
          )}
        </Panel>
        </div>
        </section>
      </div>
    </>
  )
}
