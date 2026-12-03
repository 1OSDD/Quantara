import * as TooltipPrimitive from '@radix-ui/react-tooltip'
import { cva, type VariantProps } from 'class-variance-authority'
import type { HTMLAttributes, ReactNode } from 'react'
import { cn } from '@/lib/cn'

/* ── Panel: hairline-bordered surface; no cards within cards (UI_UX_SPEC §2.3) ── */
export function Panel({ className, ...props }: HTMLAttributes<HTMLElement>) {
  return (
    <section
      className={cn('min-w-0 rounded-[var(--radius-panel)] border border-line bg-surface shadow-[var(--shadow-panel)]', className)}
      {...props}
    />
  )
}

export function PanelHeader({
  title,
  description,
  actions,
  className,
  id,
}: {
  title: ReactNode
  description?: ReactNode
  actions?: ReactNode
  className?: string
  id?: string
}) {
  return (
    <header className={cn('flex items-start justify-between gap-4 px-5 pt-4 pb-3', className)}>
      <div className="min-w-0">
        <h2 id={id} className="text-caption font-semibold tracking-[0.08em] text-fg-subtle uppercase">
          {title}
        </h2>
        {description ? <p className="mt-0.5 text-dense text-fg-muted">{description}</p> : null}
      </div>
      {actions ? <div className="flex shrink-0 items-center gap-2">{actions}</div> : null}
    </header>
  )
}

/* ── Badge ── */
const badgeVariants = cva(
  'inline-flex items-center gap-1.5 whitespace-nowrap rounded-md border px-2 py-0.5 text-caption font-semibold tracking-[0.04em]',
  {
    variants: {
      tone: {
        neutral: 'border-line bg-surface-2 text-fg-muted',
        accent: 'border-transparent bg-accent-weak text-accent',
        positive: 'border-line bg-surface text-positive',
        negative: 'border-transparent bg-negative-weak text-negative',
        warning: 'border-line bg-surface text-warning',
        info: 'border-line bg-surface text-info',
        replay: 'border-line bg-surface text-replay',
      },
    },
    defaultVariants: { tone: 'neutral' },
  },
)

export function Badge({
  className,
  tone,
  ...props
}: HTMLAttributes<HTMLSpanElement> & VariantProps<typeof badgeVariants>) {
  return <span className={cn(badgeVariants({ tone }), className)} {...props} />
}

/* ── Skeleton: layout-matching loading state (UI_UX_SPEC §9) ── */
export function Skeleton({ className }: { className?: string }) {
  return <div aria-hidden className={cn('animate-pulse rounded-md bg-surface-2', className)} />
}

/* ── Keyboard hint ── */
export function Kbd({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <kbd
      className={cn(
        'inline-flex h-5 min-w-5 items-center justify-center rounded border border-line bg-surface-2 px-1 font-mono text-[0.6875rem] font-medium text-fg-muted',
        className,
      )}
    >
      {children}
    </kbd>
  )
}

/* ── Status dot (never the sole carrier of meaning; always paired with text) ── */
export function Dot({
  tone,
  pulse = false,
}: {
  tone: 'positive' | 'negative' | 'warning' | 'info' | 'neutral' | 'replay' | 'accent'
  pulse?: boolean
}) {
  const color = {
    positive: 'bg-positive',
    negative: 'bg-negative',
    warning: 'bg-warning',
    info: 'bg-info',
    neutral: 'bg-fg-subtle',
    replay: 'bg-replay',
    accent: 'bg-accent',
  }[tone]
  return <span aria-hidden className={cn('inline-block size-2 shrink-0 rounded-full', color, pulse && 'animate-pulse-live')} />
}

/* ── Tooltip ── */
export const TooltipProvider = TooltipPrimitive.Provider

export function Tooltip({
  content,
  children,
  side = 'top',
}: {
  content: ReactNode
  children: ReactNode
  side?: 'top' | 'bottom' | 'left' | 'right'
}) {
  return (
    <TooltipPrimitive.Root>
      <TooltipPrimitive.Trigger asChild>{children}</TooltipPrimitive.Trigger>
      <TooltipPrimitive.Portal>
        <TooltipPrimitive.Content
          side={side}
          sideOffset={6}
          collisionPadding={8}
          className="z-50 max-w-xs rounded-[var(--radius-control)] border border-line bg-surface px-3 py-2 text-dense text-fg shadow-[var(--shadow-overlay)]"
        >
          {content}
        </TooltipPrimitive.Content>
      </TooltipPrimitive.Portal>
    </TooltipPrimitive.Root>
  )
}

/* ── Description list row used in detail panels ── */
export function Field({ label, children, mono = false }: { label: ReactNode; children: ReactNode; mono?: boolean }) {
  return (
    <div className="flex items-baseline justify-between gap-4 py-2">
      <dt className="text-dense text-fg-muted">{label}</dt>
      <dd className={cn('min-w-0 truncate text-right text-dense text-fg', mono && 'figure')}>{children}</dd>
    </div>
  )
}
