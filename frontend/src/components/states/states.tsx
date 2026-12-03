import { Link } from '@tanstack/react-router'
import { CircleAlert, Copy, type LucideIcon } from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { Button } from '@/components/ui/button'
import { Panel } from '@/components/ui/primitives'
import { ApiError } from '@/lib/api/client'
import { cn } from '@/lib/cn'

export function PageHeader({
  title,
  description,
  actions,
  eyebrow,
}: {
  title: string
  description?: ReactNode
  actions?: ReactNode
  eyebrow?: ReactNode
}) {
  return (
    <div className="mb-7 flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
      <div className="min-w-0">
        {eyebrow ? <div className="mb-2 text-dense text-fg-subtle">{eyebrow}</div> : null}
        <h1 className="font-display text-[2.125rem] text-fg sm:text-[2.5rem]">{title}</h1>
        {description ? <p className="mt-2 max-w-2xl text-body-sm text-fg-muted">{description}</p> : null}
      </div>
      {actions ? <div className="flex shrink-0 items-center gap-2">{actions}</div> : null}
    </div>
  )
}

/** Plain-language error with the trace id (UI_UX_SPEC §9). */
export function ErrorState({
  error,
  title = 'Something went wrong',
  onRetry,
  className,
}: {
  error: unknown
  title?: string
  onRetry?: () => void
  className?: string
}) {
  const [copied, setCopied] = useState(false)
  const api = error instanceof ApiError ? error : null
  const message =
    api?.status === 0
      ? 'The Quantara server is not reachable. Check that the backend is running, then retry.'
      : api?.message || (error instanceof Error ? error.message : 'An unexpected error occurred.')
  return (
    <div role="alert" className={cn('flex gap-3 rounded-[var(--radius-panel)] border border-line bg-surface p-4', className)}>
      <CircleAlert aria-hidden className="mt-0.5 size-5 shrink-0 text-negative" />
      <div className="min-w-0 flex-1 space-y-2">
        <p className="text-body-sm font-medium text-fg">{title}</p>
        <p className="text-dense text-fg-muted">{message}</p>
        <div className="flex flex-wrap items-center gap-3">
          {onRetry ? (
            <Button size="sm" onClick={onRetry}>
              Retry
            </Button>
          ) : null}
          {api?.traceId ? (
            <button
              type="button"
              className="inline-flex items-center gap-1.5 font-mono text-caption text-fg-muted hover:text-fg"
              onClick={() => {
                void navigator.clipboard?.writeText(api.traceId ?? '')
                setCopied(true)
              }}
            >
              <Copy aria-hidden className="size-3" /> trace {api.traceId}
              {copied ? ' · copied' : ''}
            </button>
          ) : null}
          {api?.code ? <span className="font-mono text-caption text-fg-subtle">{api.code}</span> : null}
        </div>
      </div>
    </div>
  )
}

export function EmptyState({
  icon: Icon,
  title,
  children,
  action,
  art,
}: {
  icon: LucideIcon
  title: string
  children?: ReactNode
  action?: ReactNode
  /** Engraving under /art (ionic, map, storm, forum) for welcome-type empty states. */
  art?: 'ionic' | 'map' | 'storm' | 'forum'
}) {
  return (
    <div className="flex flex-col items-center px-6 py-12 text-center">
      {art ? (
        <img src={`/art/${art}.webp`} alt="" className="engraving mb-5 h-32 w-auto object-contain opacity-90" />
      ) : (
        <span className="mb-3 flex size-10 items-center justify-center rounded-full border border-rule text-accent">
          <Icon aria-hidden className="size-5" strokeWidth={1.5} />
        </span>
      )}
      <p className="font-display text-[1.5rem] text-fg">{title}</p>
      {children ? <div className="mt-1 max-w-md text-dense text-fg-muted">{children}</div> : null}
      {action ? <div className="mt-4">{action}</div> : null}
    </div>
  )
}

/**
 * Honest placeholder for a page whose phase has not been built. It states what the page will
 * do and what it depends on, and shows no sample numbers.
 */
export function PlannedPage({
  icon: Icon,
  title,
  phase,
  summary,
  capabilities,
  dependsOn,
  concepts,
}: {
  icon: LucideIcon
  title: string
  phase: string
  summary: string
  capabilities: string[]
  dependsOn: string[]
  concepts: string[]
}) {
  return (
    <>
      <PageHeader
        title={title}
        description={summary}
        eyebrow={
          <span className="inline-flex items-center gap-1.5 rounded-full border border-line bg-surface px-2 py-0.5 font-mono text-caption text-fg-muted">
            Planned · {phase}
          </span>
        }
      />
      <Panel className="overflow-hidden">
        <div className="grid gap-px bg-line md:grid-cols-[1.4fr_1fr]">
          <div className="bg-surface p-6">
            <div className="mb-5 flex items-center gap-3">
              <span className="flex size-10 items-center justify-center rounded-[var(--radius-control)] bg-accent-weak text-accent">
                <Icon aria-hidden className="size-5" strokeWidth={1.75} />
              </span>
              <div>
                <p className="text-body-sm font-semibold text-fg">Not built yet</p>
                <p className="text-dense text-fg-muted">
                  This page arrives in {phase}. Nothing here is simulated in the meantime.
                </p>
              </div>
            </div>
            <h2 className="mb-2 text-caption font-medium tracking-wide text-fg-subtle uppercase">What it will do</h2>
            <ul className="space-y-2">
              {capabilities.map((c) => (
                <li key={c} className="flex gap-2.5 text-body-sm text-fg">
                  <span aria-hidden className="mt-2 size-1.5 shrink-0 rounded-full bg-accent" />
                  {c}
                </li>
              ))}
            </ul>
          </div>
          <div className="space-y-6 bg-surface p-6">
            <div>
              <h2 className="mb-2 text-caption font-medium tracking-wide text-fg-subtle uppercase">Depends on</h2>
              <ul className="space-y-1.5 text-dense text-fg-muted">
                {dependsOn.map((d) => (
                  <li key={d}>{d}</li>
                ))}
              </ul>
            </div>
            <div>
              <h2 className="mb-2 text-caption font-medium tracking-wide text-fg-subtle uppercase">Course concepts</h2>
              <div className="flex flex-wrap gap-1.5">
                {concepts.map((c) => (
                  <span key={c} className="rounded border border-line bg-surface-2 px-1.5 py-0.5 text-caption text-fg-muted">
                    {c}
                  </span>
                ))}
              </div>
            </div>
            <p className="text-dense text-fg-muted">
              Available now:{' '}
              <Link to="/governance" className="text-accent underline-offset-4 hover:underline">
                Governance
              </Link>{' '}
              and{' '}
              <Link to="/data-sources" className="text-accent underline-offset-4 hover:underline">
                Data Sources
              </Link>
              .
            </p>
          </div>
        </div>
      </Panel>
    </>
  )
}
