import { Link } from '@tanstack/react-router'
import type { ReactNode } from 'react'
import { AllocationDonut } from '@/components/investor/allocation'
import { ASSET_CLASS, AssetLogo } from '@/components/market/market-bits'
import { Panel } from '@/components/ui/primitives'
import { cn } from '@/lib/cn'
import type { RiskInsight } from '@/lib/domain'
import { formatPercent, formatPrice } from '@/lib/format'

interface HoldingLike {
  symbol: string
  name: string
  asset_class: string
  weight: number
}

export function byClass(holdings: HoldingLike[]) {
  const classes = [...new Set(holdings.map((h) => h.asset_class))]
  return classes
    .map((c) => ({ label: c, weight: holdings.filter((h) => h.asset_class === c).reduce((s, h) => s + h.weight, 0) }))
    .sort((a, b) => b.weight - a.weight)
}

const SEVERITY_ORDER: Record<string, number> = { high: 0, medium: 1, low: 2, info: 3 }
export const topInsight = (items: RiskInsight[]) =>
  [...items].sort((a, b) => (SEVERITY_ORDER[a.severity] ?? 9) - (SEVERITY_ORDER[b.severity] ?? 9))[0]

const SEVERITY: Record<string, string> = { high: 'High', medium: 'Medium', low: 'Low' }

export function SeverityChip({ severity, onDark = false }: { severity: string; onDark?: boolean }) {
  const label = SEVERITY[severity]
  if (!label) return null
  return (
    <span
      className={cn(
        'rounded-md px-2 py-0.5 font-sans text-[0.6875rem] font-bold tracking-[0.08em] uppercase',
        severity === 'high' || onDark ? 'bg-negative-weak text-negative' : 'bg-surface-2 text-fg-muted',
      )}
    >
      {label}
    </span>
  )
}

/** Summary card: the amount the investor planned (never a live balance) when one was given, otherwise the name. */
export function ValueCard({
  name,
  notional,
  holdings,
  extra,
  footer,
}: {
  name: string
  notional: number | null | undefined
  holdings: HoldingLike[]
  extra: Array<{ label: string; value: ReactNode; tone?: 'negative' }>
  footer?: ReactNode
}) {
  const classes = byClass(holdings)
  const price = notional ? formatPrice(notional) : null
  const [whole, cents] = price ? [price.replace(/\.\d+$/, ''), price.split('.')[1]?.slice(0, 2) ?? '00'] : [null, null]
  return (
    <Panel className="p-5 sm:p-6">
      {/* The amount is what the investor typed when planning, never a live account balance. */}
      <p className="text-caption font-semibold tracking-[0.08em] text-fg-subtle uppercase">
        {notional ? 'Amount you planned' : 'Portfolio'}
      </p>
      {whole ? (
        <>
          <p className="figure mt-3 text-[2.75rem] font-semibold leading-none tracking-tight text-fg">
            {whole}
            <span className="text-[1.5rem] text-fg-subtle">.{cents}</span>
          </p>
          <p className="mt-1.5 text-caption text-fg-subtle">Entered by you for {name}; not a live balance. No money is invested.</p>
        </>
      ) : (
        <p className="mt-3 font-display text-[2.25rem] leading-none text-fg">{name}</p>
      )}
      <dl className={cn('mt-5 grid grid-cols-2 gap-x-4 gap-y-3 border-t border-line pt-3', extra.length > 2 && 'sm:grid-cols-3')}>
        <div>
          <dt className="text-caption text-fg-subtle">Holdings</dt>
          <dd className="text-[1.15rem] font-semibold">{holdings.length}</dd>
        </div>
        <div>
          <dt className="text-caption text-fg-subtle">Types of investment</dt>
          <dd className="text-[1.15rem] font-semibold">{classes.length}</dd>
        </div>
        {extra.map((e) => (
          <div key={e.label}>
            <dt className="text-caption text-fg-subtle">{e.label}</dt>
            <dd className={cn('text-[1.15rem] font-semibold', e.tone === 'negative' && 'text-negative')}>{e.value}</dd>
          </div>
        ))}
      </dl>
      {footer ? <div className="mt-5 flex flex-wrap items-center gap-2">{footer}</div> : null}
    </Panel>
  )
}

export function AllocationCard({ name, holdings }: { name: string; holdings: HoldingLike[] }) {
  const top = byClass(holdings)[0]
  return (
    <Panel className="p-5 sm:p-6">
      <p className="mb-4 text-caption font-semibold tracking-[0.08em] text-fg-subtle uppercase">Allocation</p>
      {holdings.length === 0 ? (
        <p className="text-dense text-fg-muted">No approved holdings yet.</p>
      ) : (
        <AllocationDonut
          label={`${name} allocation`}
          items={holdings.map((h) => ({
            key: h.symbol,
            label: h.symbol,
            sub: h.name,
            weight: h.weight,
            icon: <AssetLogo item={h} size="xs" />,
          }))}
          centre={top ? formatPercent(top.weight, { dp: 0 }) : undefined}
          centreLabel={top ? (ASSET_CLASS[top.label]?.label ?? top.label).toLowerCase() : undefined}
        />
      )}
    </Panel>
  )
}

/** Share-versus-limit bar from a finding's evidence (w = share, lim = profile limit). */
export function LimitBar({ insight }: { insight: RiskInsight }) {
  const ev = insight.evidence as Record<string, unknown>
  const w = typeof ev.w === 'number' ? ev.w : null
  const lim = typeof ev.lim === 'number' ? ev.lim : null
  if (w === null || lim === null || w > 1.0001) return null
  return (
    <div className="w-full max-w-xs" aria-label={`Share ${formatPercent(w, { dp: 0 })}, limit ${formatPercent(lim, { dp: 0 })}`}>
      <p className="mb-1.5 text-caption text-fg-subtle">{insight.category_label} share</p>
      <div className="relative h-2 rounded-full bg-surface-2">
        <div className={cn('h-full rounded-full', w > lim ? 'bg-negative' : 'bg-accent')} style={{ width: `${w * 100}%` }} />
        <span aria-hidden className="absolute -top-1 h-4 w-0.5 bg-fg" style={{ left: `${lim * 100}%` }} />
      </div>
      <p className="figure mt-1 flex justify-between text-caption text-fg-subtle">
        <span>0%</span>
        <span>limit {formatPercent(lim, { dp: 0 })}</span>
        <span>100%</span>
      </p>
    </div>
  )
}

export function InsightCard({ insight, portfolioId }: { insight: RiskInsight | undefined; portfolioId: string }) {
  return (
    <Panel className="flex flex-col gap-5 p-5 sm:p-6 md:flex-row md:items-center md:justify-between">
      <div className="max-w-2xl">
        <p className="text-caption font-semibold tracking-[0.08em] text-fg-subtle uppercase">Risk insight</p>
        {insight ? (
          <>
            <p className="mt-1.5 flex flex-wrap items-center gap-3 text-[1.5rem] font-semibold leading-tight">
              {insight.title} <SeverityChip severity={insight.severity} />
            </p>
            <p className="mt-1 text-body-sm text-fg-muted">{insight.text}</p>
          </>
        ) : (
          <>
            <p className="mt-1.5 text-[1.5rem] font-semibold leading-tight">No risks above your limits</p>
            <p className="mt-1 text-body-sm text-fg-muted">
              None of Quantara’s checks was triggered. That does not mean the portfolio is safe.{' '}
              <Link to="/portfolios/$portfolioId/scenarios" params={{ portfolioId }} className="text-accent hover:underline">
                Try a what-if
              </Link>
              .
            </p>
          </>
        )}
      </div>
      {insight ? <LimitBar insight={insight} /> : null}
    </Panel>
  )
}
