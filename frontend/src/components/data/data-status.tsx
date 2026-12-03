import { CalendarCheck, ChevronDown, TriangleAlert } from 'lucide-react'
import { cn } from '@/lib/cn'
import { formatIsoDate } from '@/lib/format'
import type { Freshness } from '@/lib/metric'

const BEHIND = new Set<Freshness>(['STALE', 'CACHED'])

/**
 * One line per section saying how current its figures are, instead of a label on every number.
 * When any figure is out of date the line says so plainly (amber); it never calls old data current.
 */
export function DataStatus({
  items,
  className,
  what = 'Prices',
}: {
  items: Array<{ freshness: Freshness; as_of?: string | null }>
  className?: string
  what?: string
}) {
  const shown = items.filter((i) => i.freshness !== 'UNAVAILABLE')
  if (shown.length === 0) return null
  const dates = shown.map((i) => i.as_of).filter((d): d is string => !!d).sort()
  const latest = dates[dates.length - 1]
  const behind = shown.filter((i) => BEHIND.has(i.freshness))
  if (behind.length === 0) {
    return (
      <p className={cn('inline-flex items-center gap-1.5 text-caption text-fg-subtle', className)}>
        <CalendarCheck aria-hidden className="size-3.5" />
        {what} as of the close on {latest ? formatIsoDate(latest) : '—'}
      </p>
    )
  }
  const oldest = behind
    .map((i) => i.as_of)
    .filter((d): d is string => !!d)
    .sort()[0]
  return (
    <p className={cn('inline-flex items-center gap-1.5 text-caption font-medium text-warning', className)}>
      <TriangleAlert aria-hidden className="size-3.5" />
      {behind.length === shown.length ? `${what} are out of date` : `Some ${what.toLowerCase()} are out of date`}
      {oldest ? ` (oldest ${formatIsoDate(oldest)})` : ''}
    </p>
  )
}

export interface DataIssue {
  key: string
  title: string
  text: string
}

/** Genuine data issues gathered into one concise, expandable notice (nothing when there are none). */
export function DataNotice({ issues, className }: { issues: DataIssue[]; className?: string }) {
  if (issues.length === 0) return null
  const first = issues[0]!
  return (
    <details className={cn('group rounded-[var(--radius-panel)] border border-warning/40 bg-warning-weak/60', className)}>
      <summary className="flex cursor-pointer list-none items-start gap-2.5 px-4 py-3">
        <TriangleAlert aria-hidden className="mt-0.5 size-4 shrink-0 text-warning" />
        <span className="min-w-0 flex-1 text-dense text-fg">
          <span className="font-semibold">
            {issues.length === 1 ? first.title : `${issues.length} things to know about the data`}
          </span>
          {issues.length === 1 ? <span className="text-fg-muted"> — {first.text}</span> : null}
        </span>
        {issues.length > 1 ? (
          <span className="flex shrink-0 items-center gap-1 text-caption font-medium text-fg-muted">
            Details <ChevronDown aria-hidden className="size-3.5 transition-transform group-open:rotate-180" />
          </span>
        ) : null}
      </summary>
      {issues.length > 1 ? (
        <ul className="space-y-1.5 border-t border-warning/30 px-4 py-3 pl-11">
          {issues.map((i) => (
            <li key={i.key} className="text-dense">
              <span className="font-medium text-fg">{i.title}.</span> <span className="text-fg-muted">{i.text}</span>
            </li>
          ))}
        </ul>
      ) : null}
    </details>
  )
}
