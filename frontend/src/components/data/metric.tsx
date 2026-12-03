import { TriangleAlert } from 'lucide-react'
import { Tooltip } from '@/components/ui/primitives'
import { cn } from '@/lib/cn'
import { EM_DASH, formatBasisPoints, formatInteger, formatIsoDate, formatPercent, formatPrice, formatRatio, providerLabel } from '@/lib/format'
import { BASIS_LABEL, type Metric as MetricT } from '@/lib/metric'
import { FreshnessBadge } from './freshness-badge'
import { useReportFreshness } from './freshness-registry'

const OUT_OF_DATE = new Set(['STALE', 'CACHED', 'REPLAY'])

export function formatMetricValue(m: MetricT, opts: { signed?: boolean; dp?: number } = {}): string {
  if (m.value === null) return EM_DASH
  switch (m.unit) {
    case 'ratio':
      return formatPercent(m.value, { dp: opts.dp ?? 2, signed: opts.signed })
    case 'usd':
      return formatPrice(m.value)
    case 'bps':
      return formatBasisPoints(m.value / 10_000)
    case 'count':
      return formatInteger(m.value)
    case 'days':
      return `${formatInteger(m.value)} d`
    case 'years':
      return `${formatRatio(m.value, 1)} y`
    default:
      return formatRatio(m.value, opts.dp ?? 2)
  }
}

function ProvenanceCard({ metric }: { metric: MetricT }) {
  const s = metric.source
  const rows: Array<[string, string]> = [
    ['Source', s.provider ? providerLabel(s.provider) : EM_DASH],
    ['As of', formatIsoDate(metric.as_of)],
    ['Basis', s.basis ? BASIS_LABEL[s.basis].long : EM_DASH],
    ['Method', s.method ?? EM_DASH],
    ['Window', s.window ?? EM_DASH],
    ['Snapshot', s.dataset_snapshot ?? EM_DASH],
  ]
  return (
    <div className="space-y-2">
      <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1">
        {rows.map(([k, v]) => (
          <div key={k} className="contents">
            <dt className="text-fg-muted">{k}</dt>
            <dd className="font-mono text-[0.75rem] break-all">{v}</dd>
          </div>
        ))}
      </dl>
      {metric.warnings.map((w) => (
        <p key={w.code} className="flex gap-1.5 text-warning">
          <TriangleAlert aria-hidden className="mt-0.5 size-3.5 shrink-0" />
          <span>{w.message}</span>
        </p>
      ))}
    </div>
  )
}

/**
 * A number with its unit, freshness and provenance (UI_UX_SPEC §4). The unavailable state
 * renders an em dash and the reason — never zero, never a substituted value.
 */
export function Metric({
  label,
  metric,
  size = 'md',
  signed = false,
  className,
}: {
  label: string
  metric: MetricT
  size?: 'md' | 'lg'
  signed?: boolean
  className?: string
}) {
  useReportFreshness(metric.freshness)
  const unavailable = metric.value === null
  const text = formatMetricValue(metric, { signed })
  return (
    <div className={cn('min-w-0', className)}>
      {/* Label wraps rather than truncating; freshness sits with the value it describes. */}
      <span className="block text-dense text-fg-muted">{label}</span>
      <div className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1">
      <Tooltip content={unavailable ? metric.unavailable_reason : <ProvenanceCard metric={metric} />}>
        <button
          type="button"
          className={cn(
            'block cursor-help rounded-sm text-left tabular text-fg',
            size === 'lg' ? 'figure text-[2.25rem] font-semibold leading-none tracking-tight' : 'figure text-section font-medium tracking-tight',
            unavailable && 'text-fg-subtle',
          )}
          aria-label={`${label}: ${unavailable ? `unavailable — ${metric.unavailable_reason}` : text}`}
        >
          {text}
          {metric.warnings.length > 0 ? (
            <TriangleAlert aria-hidden className="ml-1.5 inline size-4 align-[-2px] text-warning" />
          ) : null}
        </button>
      </Tooltip>
        {/* Freshness is shown once per section (DataStatus); a value only carries its own mark
            when it is genuinely out of date, so stale data is never presented as current. */}
        {OUT_OF_DATE.has(metric.freshness) && !unavailable ? (
          <FreshnessBadge state={metric.freshness} />
        ) : null}
        {/* Total return is the norm and goes unlabelled; price return (no dividends) is flagged. */}
        {metric.return_derived && metric.source.basis === 'split_only' && !unavailable ? (
          <abbr title={BASIS_LABEL.split_only.long} className="text-caption font-medium text-warning no-underline">
            {BASIS_LABEL.split_only.short}
          </abbr>
        ) : null}
      </div>
      {unavailable && metric.unavailable_reason ? (
        <p className="mt-0.5 truncate text-caption text-fg-subtle">{metric.unavailable_reason}</p>
      ) : null}
    </div>
  )
}
