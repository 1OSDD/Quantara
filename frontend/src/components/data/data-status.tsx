import { ChevronDown } from 'lucide-react'
import { cn } from '@/lib/cn'
import { formatDay } from '@/lib/format'
import type { Freshness } from '@/lib/metric'

const BEHIND = new Set<Freshness>(['STALE', 'CACHED'])

/**
 * One quiet line per section saying which closing prices its figures use. The dates are always the
 * true ones, so old data is never presented as current; whether a delay matters for the analysis is
 * decided by the risk rules (policy-gated) and said once, near the analysis, by DataNotice.
 */
export function DataStatus({
  items,
  className,
  what = 'Closing prices',
}: {
  items: Array<{ freshness: Freshness; as_of?: string | null }>
  className?: string
  what?: string
}) {
  const shown = items.filter((i) => i.freshness !== 'UNAVAILABLE' && i.as_of)
  if (shown.length === 0) return null
  const dates = shown.map((i) => i.as_of!).sort()
  const latest = dates[dates.length - 1]!
  const older = shown.filter((i) => BEHIND.has(i.freshness) && i.as_of! < latest)
  const oldest = dates[0]!
  return (
    <p className={cn('text-caption text-fg-subtle', className)}>
      {what}, {formatDay(latest)}
      {older.length > 0 && oldest < latest
        ? `; ${shown.length === 1 ? '' : `${older.length} from `}as early as ${formatDay(oldest)}`
        : ''}
    </p>
  )
}

export interface DataIssue {
  key: string
  title: string
  text: string
  /** Affects how far the figures can be relied on (said plainly); otherwise a methodology note. */
  material?: boolean
}

/**
 * Data issues near the analysis they affect. Material ones (decided by the risk rules and the
 * monitor, not by the interface) get one plain line each; methodology notes sit in a closed
 * "About this analysis" disclosure. Nothing renders when there is nothing to say.
 */
export function DataNotice({ issues, className }: { issues: DataIssue[]; className?: string }) {
  const material = issues.filter((i) => i.material)
  const notes = issues.filter((i) => !i.material)
  if (issues.length === 0) return null
  return (
    <div className={cn('space-y-2', className)}>
      {material.map((i) => (
        <p key={i.key} className="border-l-2 border-warning pl-3 text-dense">
          <span className="font-semibold text-fg">{i.title}.</span> <span className="text-fg-muted">{i.text}</span>
        </p>
      ))}
      {notes.length > 0 ? (
        <details className="group text-dense">
          <summary className="inline-flex cursor-pointer list-none items-center gap-1 text-fg-muted hover:text-fg">
            About this analysis
            <span className="text-fg-subtle">({notes.length})</span>
            <ChevronDown aria-hidden className="size-3.5 transition-transform group-open:rotate-180" />
          </summary>
          <ul className="mt-2 space-y-1.5 border-l border-line pl-3">
            {notes.map((i) => (
              <li key={i.key}>
                <span className="font-medium text-fg">{i.title}.</span> <span className="text-fg-muted">{i.text}</span>
              </li>
            ))}
          </ul>
        </details>
      ) : null}
    </div>
  )
}
