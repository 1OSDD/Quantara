import * as Dialog from '@radix-ui/react-dialog'
import { useQuery } from '@tanstack/react-query'
import { Link, createFileRoute, useNavigate } from '@tanstack/react-router'
import { ArrowLeft, ArrowRight, Plus, Scale, Undo2, Wand2 } from 'lucide-react'
import { useCallback, useEffect, useMemo, useState, type DragEvent } from 'react'
import { AllocationRing, DraftCheck, HoldingRow } from '@/components/studio/composition'
import { DRAG_TYPE, Library, toItem, type StudioItem } from '@/components/studio/library'
import { ErrorState } from '@/components/states/states'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/primitives'
import {
  addShare,
  allocationStatus,
  isComplete,
  remainingPct,
  removeShare,
  scaleTo100,
  setShare,
  splitEvenly,
  type Share,
} from '@/lib/allocation'
import { cn } from '@/lib/cn'
import { GOALS, instrumentsQuery, portfolioQuery, useCreatePortfolio, useProposeChange, type HoldingIn } from '@/lib/domain'

export const Route = createFileRoute('/_app/portfolios/new')({
  validateSearch: (s: Record<string, unknown>): { edit?: string; starter?: number; add?: string } => {
    const n = Number(s.starter)
    return {
      edit: typeof s.edit === 'string' && s.edit ? s.edit : undefined,
      add: typeof s.add === 'string' && /^[A-Za-z0-9./-]{1,20}$/.test(s.add) ? s.add : undefined,
      starter: Number.isInteger(n) && n >= 0 && n < STARTERS.length ? n : undefined,
    }
  },
  component: StudioPage,
})

/** Example starting points for beginners. Not recommendations: Quantara checks any mix against
 * the investor's profile before it is saved. Weights are percentages chosen by hand. */
const STARTERS: Array<{ title: string; text: string; mix: Array<[string, number]> }> = [
  { title: 'Simple three-fund mix', text: 'US stocks, international stocks and bonds.', mix: [['VTI', 60], ['VEA', 20], ['AGG', 20]] },
  { title: 'Steadier mix', text: 'Mostly bonds, some stocks.', mix: [['AGG', 45], ['SHY', 30], ['VTI', 25]] },
  { title: 'Growth mix', text: 'Mostly stocks, a little gold and bonds.', mix: [['VTI', 55], ['VEA', 15], ['QQQ', 15], ['AGG', 10], ['GLD', 5]] },
]

const fmt = (pct: number) => (Number.isInteger(pct) ? String(pct) : pct.toFixed(2).replace(/0$/, ''))

function StudioPage() {
  const { edit, starter, add } = Route.useSearch()
  const existing = useQuery({ ...portfolioQuery(edit ?? ''), enabled: !!edit })
  const catalogue = useQuery(instrumentsQuery({}))
  if (edit && existing.isError) return <ErrorState error={existing.error} title="Couldn't load this portfolio" />
  if ((edit && !existing.data) || !catalogue.data) return <Skeleton className="h-[32rem] w-full" />
  const meta = new Map<string, StudioItem>(catalogue.data.map((i) => [i.symbol, toItem(i)]))
  const example = !edit && starter !== undefined ? STARTERS[starter] : undefined
  const rows: Share[] = existing.data
    ? existing.data.holdings.map((h) => ({ symbol: h.symbol, pct: Math.round(h.weight * 10000) / 100 }))
    : example
      ? example.mix.map(([symbol, pct]) => ({ symbol, pct }))
      : add && meta.has(add)
        ? addShare([], add)
        : []
  return (
    <Studio
      key={edit ?? `new-${starter ?? ''}-${add ?? ''}`}
      edit={edit}
      editName={existing.data?.name}
      initialRows={rows}
      initialMeta={meta}
      initialExample={example?.title}
    />
  )
}

function Studio({
  edit,
  editName,
  initialRows,
  initialMeta,
  initialExample,
}: {
  edit?: string
  editName?: string
  initialRows: Share[]
  initialMeta: Map<string, StudioItem>
  initialExample?: string
}) {
  const navigate = useNavigate()
  const [name, setName] = useState('My portfolio')
  const [goal, setGoal] = useState('grow')
  const [amount, setAmount] = useState('')
  const [rows, setRows] = useState<Share[]>(initialRows)
  const [meta, setMeta] = useState(initialMeta)
  const [example, setExample] = useState(initialExample)
  const [history, setHistory] = useState<Share[][]>([])
  const [fresh, setFresh] = useState<string | null>(null)
  const [removed, setRemoved] = useState<{ name: string; rows: Share[] } | null>(null)
  const [dropping, setDropping] = useState(false)
  const [sheet, setSheet] = useState(false)
  const create = useCreatePortfolio()
  const propose = useProposeChange(edit ?? '')

  const held = useMemo(() => new Set(rows.map((r) => r.symbol)), [rows])
  const status = allocationStatus(rows)
  const complete = isComplete(rows)
  const left = remainingPct(rows)

  /* History: every action that changes the mix records the state before it. */
  const snapshot = useCallback(() => setHistory((h) => (h[h.length - 1] === rows ? h : [...h.slice(-49), rows])), [rows])
  const apply = (next: Share[]) => {
    snapshot()
    setRows(next)
  }
  const undo = useCallback(() => {
    setHistory((h) => {
      const prev = h[h.length - 1]
      if (prev) setRows(prev)
      return h.slice(0, -1)
    })
    setRemoved(null)
  }, [])
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const typing = e.target instanceof HTMLElement && /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName) && (e.target as HTMLInputElement).type !== 'range'
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'z' && !e.shiftKey && !typing) {
        e.preventDefault()
        undo()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [undo])
  useEffect(() => {
    if (!fresh) return
    const t = setTimeout(() => setFresh(null), 1400)
    return () => clearTimeout(t)
  }, [fresh])
  useEffect(() => {
    if (!removed) return
    const t = setTimeout(() => setRemoved(null), 6000)
    return () => clearTimeout(t)
  }, [removed])

  const add = (item: StudioItem) => {
    if (held.has(item.symbol)) return
    setMeta((m) => new Map(m).set(item.symbol, item))
    apply(addShare(rows, item.symbol))
    setFresh(item.symbol)
  }
  const remove = (symbol: string) => {
    setRemoved({ name: meta.get(symbol)?.name ?? symbol, rows })
    apply(removeShare(rows, symbol))
  }
  const useExample = (i: number) => {
    const s = STARTERS[i]!
    apply(s.mix.map(([symbol, pct]) => ({ symbol, pct })))
    setExample(s.title)
  }

  const onDragOver = (e: DragEvent) => {
    if (!e.dataTransfer.types.includes(DRAG_TYPE)) return
    e.preventDefault()
    e.dataTransfer.dropEffect = 'copy'
    setDropping(true)
  }
  const onDrop = (e: DragEvent) => {
    setDropping(false)
    const raw = e.dataTransfer.getData(DRAG_TYPE)
    if (!raw) return
    e.preventDefault()
    try {
      add(JSON.parse(raw) as StudioItem)
    } catch {
      /* not a Quantara item */
    }
  }

  const holdings: HoldingIn[] = rows.map((r) => ({ symbol: r.symbol, weight: r.pct / 100 }))
  const submitting = create.isPending || propose.isPending
  const submitError = create.error ?? propose.error
  const submit = () => {
    if (!complete) return
    if (edit) {
      propose.mutate({ holdings }, { onSuccess: () => void navigate({ to: '/portfolios/$portfolioId', params: { portfolioId: edit } }) })
    } else {
      const n = Number(amount.replace(/[, ]/g, ''))
      create.mutate(
        { name: name.trim() || 'My portfolio', goal, notional_usd: amount && Number.isFinite(n) && n > 0 ? n : null, holdings },
        { onSuccess: (pr) => void navigate({ to: '/portfolios/$portfolioId', params: { portfolioId: pr.portfolio_id } }) },
      )
    }
  }

  const fitLabel = status === 'over' ? 'Scale down to 100%' : `Fill the remaining ${fmt(left)}% in proportion`

  return (
    <div className="pb-24 lg:pb-0">
      {/* ── Header: the portfolio's name is the title ── */}
      <header className="mb-8">
        <Link
          to={edit ? '/portfolios/$portfolioId' : '/portfolios'}
          params={edit ? { portfolioId: edit } : undefined}
          className="inline-flex items-center gap-1 text-dense text-fg-muted hover:text-fg"
        >
          <ArrowLeft aria-hidden className="size-3.5" /> {edit ? 'Back to portfolio' : 'Portfolios'}
        </Link>
        <p className="mt-4 text-dense font-medium text-accent">Portfolio Studio</p>
        {edit ? (
          <h1 className="mt-1 font-display text-[2.5rem] leading-none sm:text-[3.25rem]">Change {editName}</h1>
        ) : (
          <>
            <h1 className="sr-only">New portfolio</h1>
            <label className="mt-1 block">
              <span className="sr-only">Portfolio name</span>
              <input
                value={name}
                maxLength={80}
                onChange={(e) => setName(e.target.value)}
                className="w-full max-w-2xl border-b border-transparent bg-transparent font-display text-[2.5rem] leading-tight text-fg hover:border-line focus:border-accent focus:outline-none sm:text-[3.25rem]"
              />
            </label>
            <div className="mt-4 flex flex-wrap items-center gap-x-6 gap-y-3 text-dense">
              <label className="flex items-center gap-2 text-fg-muted">
                Goal
                <select
                  value={goal}
                  onChange={(e) => setGoal(e.target.value)}
                  className="h-9 rounded-[8px] border border-line bg-surface px-2 text-body-sm text-fg"
                >
                  {GOALS.map((g) => (
                    <option key={g.value} value={g.value}>
                      {g.label}
                    </option>
                  ))}
                </select>
              </label>
              <label className="flex items-center gap-2 text-fg-muted">
                Amount you plan (optional)
                <span className="flex h-9 items-center rounded-[8px] border border-line bg-surface pl-2 text-body-sm text-fg">
                  $
                  <input
                    inputMode="decimal"
                    value={amount}
                    onChange={(e) => setAmount(e.target.value)}
                    placeholder="10,000"
                    className="figure h-full w-24 bg-transparent px-1 focus:outline-none"
                  />
                </span>
              </label>
            </div>
          </>
        )}
      </header>

      <div className="grid gap-8 lg:grid-cols-[19rem_minmax(0,1fr)] xl:grid-cols-[21rem_minmax(0,1fr)] xl:gap-10">
        {/* ── Library (desktop) ── */}
        <aside
          aria-label="Investment library"
          className="hidden lg:sticky lg:top-0 lg:flex lg:h-[calc(100dvh-60px-4rem)] lg:flex-col"
        >
          <h2 className="mb-3 font-display text-[1.5rem] leading-none">Investments</h2>
          <p className="mb-4 text-dense text-fg-muted">Drag into your portfolio, or use +.</p>
          <Library held={held} onAdd={add} className="flex-1" />
        </aside>

        {/* ── Workspace ── */}
        <div
          onDragOver={onDragOver}
          onDragLeave={(e) => {
            if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setDropping(false)
          }}
          onDrop={onDrop}
          className={cn(
            'relative min-w-0 rounded-[var(--radius-sheet)] border-2 border-dashed p-4 transition-colors sm:p-6',
            dropping ? 'border-accent bg-accent-weak/40' : 'border-transparent bg-surface',
          )}
        >
          <section aria-label="Your portfolio">
          {dropping ? (
            <p className="pointer-events-none absolute inset-x-0 top-3 z-10 text-center text-dense font-semibold text-accent">
              Drop to add to your portfolio
            </p>
          ) : null}

          {example && rows.length > 0 ? (
            <p className="mb-5 rounded-[10px] bg-surface-2 px-4 py-3 text-dense text-fg">
              <span className="font-semibold">Example starting point: {example}.</span> A place to begin, not a recommendation:
              change anything, and Quantara checks the result against your profile.
            </p>
          ) : null}

          <div className="grid items-center gap-5 max-md:grid-cols-[auto_minmax(0,1fr)] md:grid-cols-[auto_minmax(0,1fr)] md:items-start md:gap-10">
            <AllocationRing rows={rows} meta={meta} />
            <div className="hidden md:block">
              <DraftCheck rows={rows} />
            </div>
            <div className="md:hidden">
              <p className="text-body-sm text-fg-muted">
                {rows.length === 0
                  ? 'Choose what to hold, then shape each share.'
                  : `${rows.length} holding${rows.length === 1 ? '' : 's'}. The check runs at 100%.`}
              </p>
              <Button variant="primary" className="mt-3" onClick={() => setSheet(true)}>
                <Plus aria-hidden /> Add investments
              </Button>
            </div>
          </div>

          <div className="mt-8 flex items-center justify-between gap-3 border-t border-line pt-5">
            <h2 className="text-body-sm font-semibold text-fg">
              {rows.length === 0 ? 'Holdings' : `${rows.length} holding${rows.length === 1 ? '' : 's'}`}
            </h2>
            <Button size="sm" variant="secondary" onClick={() => setSheet(true)} className="max-md:hidden lg:hidden">
              <Plus aria-hidden /> Add investments
            </Button>
          </div>

          {rows.length === 0 ? (
            <div className="mt-4 rounded-[14px] border border-line p-5">
              <p className="text-body-sm text-fg">
                <span className="hidden lg:inline">Drag investments here from the library, or start from an example.</span>
                <span className="lg:hidden">Add investments, or start from an example.</span>
              </p>
              <ul className="mt-4 grid gap-3 sm:grid-cols-3">
                {STARTERS.map((s, i) => (
                  <li key={s.title}>
                    <button
                      type="button"
                      onClick={() => useExample(i)}
                      className="group h-full w-full rounded-[12px] bg-surface-2/70 p-4 text-left transition-colors hover:bg-accent-weak"
                    >
                      <span className="block text-body-sm font-semibold text-fg group-hover:text-accent">{s.title}</span>
                      <span className="mt-1 block text-caption text-fg-muted">{s.text}</span>
                      <span className="figure mt-2 block text-caption text-fg-subtle">
                        {s.mix.map(([sym, w]) => `${sym} ${w}%`).join(' · ')}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          ) : (
            <ul className="mt-2 -mx-3 divide-y divide-line/70">
              {rows.map((r) => {
                const item = meta.get(r.symbol) ?? { symbol: r.symbol, name: r.symbol, asset_class: '' }
                return (
                  <HoldingRow
                    key={r.symbol}
                    row={r}
                    item={item}
                    fresh={fresh === r.symbol}
                    onCommitStart={snapshot}
                    onChange={(pct) => setRows((cur) => setShare(cur, r.symbol, pct))}
                    onRemove={() => remove(r.symbol)}
                  />
                )
              })}
            </ul>
          )}

          <div className="mt-8 border-t border-line pt-6 md:hidden">
            <DraftCheck rows={rows} />
          </div>

          {/* ── Actions: whole-mix changes say what they do before they run ── */}
          <div className="sticky bottom-[calc(58px+env(safe-area-inset-bottom))] z-10 -mx-4 mt-6 border-t border-line bg-surface/95 px-4 py-3 backdrop-blur sm:-mx-6 sm:px-6 md:-bottom-12 lg:rounded-b-[var(--radius-sheet)]">
            <div className="flex flex-wrap items-center gap-2">
              {rows.length > 1 ? (
                <Button size="sm" variant="ghost" className="max-sm:px-2" onClick={() => apply(splitEvenly(rows))}>
                  <Scale aria-hidden /> Split evenly
                </Button>
              ) : null}
              {rows.length > 0 && status !== 'complete' ? (
                <Button size="sm" variant="ghost" className="max-sm:px-2" onClick={() => apply(scaleTo100(rows))}>
                  <Wand2 aria-hidden />
                  <span aria-hidden className="sm:hidden">
                    {status === 'over' ? 'Scale to 100%' : 'Fill to 100%'}
                  </span>
                  <span className="max-sm:sr-only">{fitLabel}</span>
                </Button>
              ) : null}
              <Button
                size="sm"
                variant="ghost"
                className="max-sm:px-2"
                onClick={undo}
                disabled={history.length === 0}
                aria-keyshortcuts="Control+Z Meta+Z"
              >
                <Undo2 aria-hidden /> <span className="max-sm:sr-only">Undo</span>
              </Button>
              <Button variant="primary" className="ml-auto" disabled={!complete || submitting} onClick={submit}>
                {edit ? 'Review the change' : 'Create and review'} <ArrowRight aria-hidden />
              </Button>
            </div>
            {submitError ? (
              <ErrorState error={submitError} title="Couldn't save the plan" className="mt-2" />
            ) : (
              <p className="mt-1.5 text-caption text-fg-subtle">
                {complete
                  ? 'Next you review the plan. Nothing is saved until you approve it.'
                  : 'The shares must add up to exactly 100%.'}
              </p>
            )}
          </div>

          {removed ? (
            <output className="animate-rise fixed inset-x-4 bottom-[calc(140px+env(safe-area-inset-bottom))] z-40 mx-auto flex max-w-sm items-center gap-3 rounded-[12px] bg-fg px-4 py-3 text-dense text-canvas shadow-[var(--shadow-overlay)] md:bottom-24">
              <span className="flex-1 truncate">Removed {removed.name}</span>
              <button type="button" onClick={undo} className="font-semibold text-frame-accent hover:underline">
                Undo
              </button>
            </output>
          ) : null}
          </section>
        </div>
      </div>

      {/* ── Library (phones and tablets): a bottom sheet ── */}
      <Dialog.Root open={sheet} onOpenChange={setSheet}>
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-50 bg-black/35 backdrop-blur-[2px] lg:hidden" />
          <Dialog.Content
            aria-describedby={undefined}
            className="animate-sheet fixed inset-x-0 bottom-0 z-50 flex h-[85dvh] flex-col rounded-t-[22px] bg-canvas px-4 pt-2 pb-[max(1rem,env(safe-area-inset-bottom))] shadow-[var(--shadow-overlay)] lg:hidden"
          >
            <span aria-hidden className="mx-auto mb-3 h-1 w-10 rounded-full bg-line-strong/50" />
            <div className="mb-3 flex items-center justify-between">
              <Dialog.Title className="font-display text-[1.6rem] leading-none">Add investments</Dialog.Title>
              <Dialog.Close asChild>
                <Button size="sm" variant="primary">
                  Done
                </Button>
              </Dialog.Close>
            </div>
            <p className="mb-3 text-dense text-fg-muted">
              {rows.length} added · {status === 'over' ? `${fmt(-left)}% too much` : `${fmt(Math.max(0, left))}% left to place`}
            </p>
            <Library held={held} onAdd={add} draggable={false} className="min-h-0 flex-1" />
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
    </div>
  )
}
