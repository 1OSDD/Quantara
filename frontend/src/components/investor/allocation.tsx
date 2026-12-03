import type { ReactNode } from 'react'
import { cn } from '@/lib/cn'
import { formatPercent } from '@/lib/format'

/** Categorical allocation palette (token-driven, both themes). */
export const SEGMENT = ['var(--seg-1)', 'var(--seg-2)', 'var(--seg-3)', 'var(--seg-4)', 'var(--seg-5)', 'var(--seg-6)']

export interface Slice {
  key: string
  label: string
  sub?: string
  weight: number
  /** Optional mark (e.g. a company logo) shown before the label in legends. */
  icon?: ReactNode
}

export function AllocationBar({ items, label }: { items: Slice[]; label: string }) {
  const total = items.reduce((s, i) => s + i.weight, 0) || 1
  return (
    <div>
      <div aria-hidden className="flex h-2.5 w-full overflow-hidden rounded-full bg-surface-2">
        {items.map((i, n) => (
          <span key={i.key} style={{ width: `${(i.weight / total) * 100}%`, background: SEGMENT[n % SEGMENT.length] }} />
        ))}
      </div>
      <ul aria-label={label} className="mt-3 grid grid-cols-1 gap-x-6 gap-y-1.5 sm:grid-cols-2">
        {items.map((i, n) => (
          <li key={i.key} className="flex items-center gap-2 text-dense">
            <span aria-hidden className="size-2.5 shrink-0 rounded-sm" style={{ background: SEGMENT[n % SEGMENT.length] }} />
            <span className="min-w-0 flex-1 truncate text-fg">{i.label}</span>
            <span className="figure text-fg-muted">{formatPercent(i.weight, { dp: 1 })}</span>
          </li>
        ))}
      </ul>
    </div>
  )
}

/** Donut with a centre figure and a ruled legend (slide 01/04 "Allocation"). Max six slices; the rest grouped. */
export function AllocationDonut({
  items,
  label,
  centre,
  centreLabel,
  className,
}: {
  items: Slice[]
  label: string
  centre?: string
  centreLabel?: string
  className?: string
}) {
  const sorted = [...items].sort((a, b) => b.weight - a.weight)
  const shown = sorted.length > 6 ? [...sorted.slice(0, 5), { key: 'other', label: 'Other', weight: sorted.slice(5).reduce((s, i) => s + i.weight, 0) }] : sorted
  const total = shown.reduce((s, i) => s + i.weight, 0) || 1
  const R = 15.9155
  const offsets = shown.map((_, n) => shown.slice(0, n).reduce((s, i) => s + (i.weight / total) * 100, 0))
  return (
    <div className={cn('flex flex-col gap-5 sm:flex-row sm:items-center', className)}>
      <div className="relative mx-auto size-36 shrink-0 sm:mx-0">
        <svg viewBox="0 0 42 42" className="size-full -rotate-90" role="img" aria-label={label}>
          <circle cx="21" cy="21" r={R} fill="none" stroke="var(--surface-2)" strokeWidth="7" />
          {shown.map((s, n) => {
            const len = (s.weight / total) * 100
            return (
              <circle
                key={s.key}
                cx="21"
                cy="21"
                r={R}
                fill="none"
                stroke={SEGMENT[n % SEGMENT.length]}
                strokeWidth="7"
                strokeDasharray={`${Math.max(0, len - 0.6)} ${100 - Math.max(0, len - 0.6)}`}
                strokeDashoffset={-(offsets[n] ?? 0)}
              />
            )
          })}
        </svg>
        {centre ? (
          <div className="absolute inset-0 flex flex-col items-center justify-center text-center">
            <span className="figure text-[1.6rem] font-semibold leading-none text-fg">{centre}</span>
            {centreLabel ? <span className="mt-0.5 max-w-20 text-[0.625rem] leading-tight text-fg-subtle">{centreLabel}</span> : null}
          </div>
        ) : null}
      </div>
      <ul aria-label={`${label} legend`} className="min-w-0 flex-1">
        {shown.map((s, n) => (
          <li key={s.key} className="grid grid-cols-[0.75rem_minmax(4.5rem,auto)_1fr_3rem] items-center gap-2 border-b border-line py-1.5 text-dense last:border-0">
            <span aria-hidden className="size-2.5 rounded-[3px]" style={{ background: SEGMENT[n % SEGMENT.length] }} />
            <span className="figure flex items-center gap-1.5 font-medium text-fg">
              {s.icon}
              {s.label}
            </span>
            <span className="truncate text-fg-subtle">{s.sub ?? ''}</span>
            <span className="figure text-right text-fg">{formatPercent(s.weight, { dp: 0 })}</span>
          </li>
        ))}
      </ul>
    </div>
  )
}
