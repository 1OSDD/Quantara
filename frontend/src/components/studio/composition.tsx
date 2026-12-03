import { useQuery } from '@tanstack/react-query'
import { Minus, Plus, X } from 'lucide-react'
import { useEffect, useId, useState, type KeyboardEvent } from 'react'
import { ASSET_CLASS, AssetLogo } from '@/components/market/market-bits'
import { Skeleton } from '@/components/ui/primitives'
import { RiskBearing, holdingColors } from '@/components/viz/portfolio-viz'
import { allocationStatus, isComplete, remainingPct, totalPct, type Share } from '@/lib/allocation'
import { cn } from '@/lib/cn'
import { draftCheckQuery, type HoldingIn } from '@/lib/domain'
import type { StudioItem } from './library'

const fmt = (pct: number) => (Number.isInteger(pct) ? String(pct) : pct.toFixed(2).replace(/0$/, ''))

/** The mix as a ring: each holding's share in its class colour; the centre reads the total. */
export function AllocationRing({
  rows,
  meta,
  className,
}: {
  rows: Share[]
  meta: Map<string, StudioItem>
  className?: string
}) {
  const total = totalPct(rows)
  const status = allocationStatus(rows)
  const r = 84
  const c = 2 * Math.PI * r
  const scale = total > 100 ? 100 / total : 1
  const colors = holdingColors(rows.map((x) => ({ ...x, weight: x.pct, name: '', asset_class: meta.get(x.symbol)?.asset_class ?? '' })))
  const gap = rows.length > 1 ? 3 : 0
  const starts = rows.map((_, i) => rows.slice(0, i).reduce((s, x) => s + (x.pct / 100) * scale * c, 0))
  const left = remainingPct(rows)
  return (
    <div className={cn('relative size-[150px] shrink-0 md:size-[220px]', className)}>
      <svg viewBox="0 0 200 200" className="size-full -rotate-90" aria-hidden>
        <circle cx="100" cy="100" r={r} fill="none" stroke="var(--surface-2)" strokeWidth="22" />
        {rows.map((row, i) => {
          const len = Math.max(0, (row.pct / 100) * scale * c - gap)
          return (
            <circle
              key={row.symbol}
              cx="100"
              cy="100"
              r={r}
              fill="none"
              stroke={colors.get(row.symbol)?.color}
              strokeOpacity={colors.get(row.symbol)?.opacity}
              strokeWidth="22"
              strokeDasharray={`${len} ${c}`}
              strokeDashoffset={-(starts[i] ?? 0)}
              className="transition-[stroke-dasharray,stroke-dashoffset] duration-500 ease-[var(--ease-out)]"
            />
          )
        })}
        {status === 'over' ? (
          <circle cx="100" cy="100" r="98" fill="none" stroke="var(--negative)" strokeWidth="3" strokeDasharray={`${c} ${c}`} />
        ) : null}
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center text-center">
        <span className={cn('figure font-display text-[2.25rem] leading-none md:text-[3rem]', status === 'over' ? 'text-negative' : 'text-fg')}>
          {fmt(total)}
          <span className="text-[1.2rem] md:text-[1.6rem]">%</span>
        </span>
        <span className={cn('mt-1 text-caption', status === 'over' ? 'font-medium text-negative' : 'text-fg-muted')}>
          {status === 'empty'
            ? 'Nothing added yet'
            : status === 'complete'
              ? 'Fully allocated'
              : status === 'over'
                ? `${fmt(-left)}% too much`
                : `${fmt(left)}% left to place`}
        </span>
      </div>
    </div>
  )
}

/** One holding: drag the slider, step by 1%, or type an exact share. */
export function HoldingRow({
  row,
  item,
  fresh,
  onChange,
  onCommitStart,
  onRemove,
}: {
  row: Share
  item: StudioItem
  fresh: boolean
  onChange: (pct: number) => void
  onCommitStart: () => void
  onRemove: () => void
}) {
  const [draft, setDraft] = useState<string | null>(null)
  const cls = ASSET_CLASS[item.asset_class]
  const commit = () => {
    if (draft === null) return
    const n = Number(draft.replace(',', '.').replace('%', ''))
    if (Number.isFinite(n)) {
      onCommitStart()
      onChange(n)
    }
    setDraft(null)
  }
  const onKey = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Enter') commit()
    if (e.key === 'Escape') setDraft(null)
  }
  const zero = row.pct <= 0
  return (
    <li
      className={cn(
        'grid grid-cols-[auto_minmax(0,1fr)_auto] items-center gap-x-3 gap-y-2 rounded-[12px] px-3 py-3 transition-colors duration-700 sm:grid-cols-[auto_minmax(0,1fr)_minmax(9rem,14rem)_auto_auto] sm:gap-x-4',
        fresh ? 'bg-accent-weak' : 'bg-transparent',
      )}
    >
      <AssetLogo item={item} size="md" />
      <div className="min-w-0 leading-tight">
        <p className="truncate text-body-sm font-semibold text-fg">{item.name}</p>
        <p className="figure truncate text-caption text-fg-subtle">
          {item.symbol}
          {cls ? ` · ${cls.label}` : ''}
          {zero ? <span className="ml-1.5 font-medium text-warning">set a share</span> : null}
        </p>
      </div>
      <input
        type="range"
        min={0}
        max={100}
        step={0.5}
        value={row.pct}
        aria-label={`Share of ${item.name}`}
        aria-valuetext={`${fmt(row.pct)} percent`}
        onPointerDown={onCommitStart}
        onKeyDown={(e) => {
          if (!e.repeat) onCommitStart()
        }}
        onChange={(e) => onChange(Number(e.target.value))}
        className="studio-range col-span-2 col-start-2 row-start-2 w-full sm:col-span-1 sm:col-start-auto sm:row-start-auto"
        style={{ ['--fill' as string]: `${row.pct}%` }}
      />
      <div className="flex items-center rounded-[10px] border border-line bg-surface">
        <button
          type="button"
          aria-label={`Lower ${item.name} by 1%`}
          onClick={() => {
            onCommitStart()
            onChange(Math.floor(row.pct - 1 + 1e-9))
          }}
          className="flex size-9 items-center justify-center text-fg-muted hover:text-fg active:scale-90"
        >
          <Minus aria-hidden className="size-3.5" />
        </button>
        <label className="flex items-baseline">
          <span className="sr-only">Exact share of {item.name}, percent</span>
          <input
            inputMode="decimal"
            value={draft ?? fmt(row.pct)}
            onFocus={(e) => {
              setDraft(fmt(row.pct))
              e.currentTarget.select()
            }}
            onChange={(e) => setDraft(e.target.value)}
            onBlur={commit}
            onKeyDown={onKey}
            className="figure w-12 bg-transparent text-right text-body-sm font-semibold text-fg focus:outline-none"
          />
          <span className="pr-1 text-caption text-fg-subtle">%</span>
        </label>
        <button
          type="button"
          aria-label={`Raise ${item.name} by 1%`}
          onClick={() => {
            onCommitStart()
            onChange(Math.ceil(row.pct + 1 - 1e-9))
          }}
          className="flex size-9 items-center justify-center text-fg-muted hover:text-fg active:scale-90"
        >
          <Plus aria-hidden className="size-3.5" />
        </button>
      </div>
      <button
        type="button"
        onClick={onRemove}
        aria-label={`Remove ${item.name}`}
        className="col-start-1 row-start-2 flex size-9 items-center justify-center justify-self-center rounded-full text-fg-subtle hover:bg-negative-weak hover:text-negative sm:col-start-auto sm:row-start-auto"
      >
        <X aria-hidden className="size-4" />
      </button>
    </li>
  )
}

function useDebounced<T>(value: T, ms: number): T {
  const [v, setV] = useState(value)
  useEffect(() => {
    const t = setTimeout(() => setV(value), ms)
    return () => clearTimeout(t)
  }, [value, ms])
  return v
}

/** Draft check: once the mix is complete (and has stopped changing for a moment) Quantara runs
 * its risk check on it. Nothing is saved; the result is labelled as a draft. */
export function DraftCheck({ rows }: { rows: Share[] }) {
  const titleId = useId()
  const complete = isComplete(rows)
  const holdings: HoldingIn[] = rows.map((r) => ({ symbol: r.symbol, weight: r.pct / 100 }))
  const settled = useDebounced(complete ? JSON.stringify(holdings) : '', 700)
  const live = complete ? JSON.stringify(holdings) : ''
  const q = useQuery({ ...draftCheckQuery(settled ? (JSON.parse(settled) as HoldingIn[]) : []), enabled: !!settled })
  const status = allocationStatus(rows)
  const waiting = complete && (settled !== live || q.isFetching)

  return (
    <section aria-labelledby={titleId} aria-busy={waiting} className="min-w-0">
      <div className="flex items-baseline justify-between gap-3">
        <h2 id={titleId} className="font-display text-[1.5rem] leading-none">
          Draft check
        </h2>
        <span className="text-caption text-fg-subtle">Not saved · past year of prices</span>
      </div>
      {!complete ? (
        <p className="mt-4 text-body-sm text-fg-muted">
          {status === 'empty'
            ? 'Add investments and Quantara checks the mix as soon as it adds up to 100%.'
            : status === 'over'
              ? `The shares add up to ${fmt(totalPct(rows))}%. Lower some, or scale them to fit, and the check runs.`
              : rows.some((r) => r.pct <= 0)
                ? 'Give every holding a share, or remove it, and the check runs.'
                : `Place the remaining ${fmt(remainingPct(rows))}% and the check runs.`}
        </p>
      ) : null}
      {complete && !q.data ? <Skeleton className="mt-4 h-32 w-full" /> : null}
      {q.isError ? <p className="mt-4 text-dense text-negative">The check could not run right now. Your mix is kept.</p> : null}
      {complete && q.data ? (
        <div className={cn('mt-4 transition-opacity duration-300', waiting && 'opacity-50')}>
          {!q.data.analytics.available ? (
            <p className="text-body-sm text-fg-muted">{q.data.analytics.unavailable_reason}</p>
          ) : q.data.analytics.volatility.value !== null && q.data.analytics.volatility.value !== undefined ? (
            <RiskBearing
              volatility={q.data.analytics.volatility.value}
              limit={q.data.diagnosis.limits?.vol_max ?? null}
              profileLabel={q.data.diagnosis.profile_label}
            />
          ) : null}
          <ul className="mt-6 space-y-3">
            {q.data.diagnosis.insights.length === 0 ? (
              <li className="text-body-sm text-fg-muted">
                None of Quantara’s {q.data.diagnosis.checks_run} checks found a problem for a {q.data.diagnosis.profile_label}{' '}
                investor. That does not mean it cannot lose value.
              </li>
            ) : (
              q.data.diagnosis.insights.slice(0, 3).map((i) => (
                <li key={`${i.rule_id}-${i.subject ?? ''}`} className="border-l-2 pl-3" style={{ borderColor: i.severity === 'high' ? 'var(--negative)' : i.severity === 'medium' ? 'var(--warning)' : 'var(--border-strong)' }}>
                  <p className="text-body-sm font-semibold text-fg">{i.title}</p>
                  <p className="text-dense text-fg-muted">{i.text}</p>
                </li>
              ))
            )}
          </ul>
          {q.data.diagnosis.insights.length > 3 ? (
            <p className="mt-2 text-caption text-fg-subtle">and {q.data.diagnosis.insights.length - 3} more in the full review</p>
          ) : null}
          {q.data.diagnosis.profile_is_default ? (
            <p className="mt-4 text-caption text-fg-subtle">Judged as a {q.data.diagnosis.profile_label} investor until you set your profile.</p>
          ) : null}
          <p className="mt-2 text-caption text-fg-subtle">Limits are Quantara policy assumptions, not advice.</p>
        </div>
      ) : null}
    </section>
  )
}
