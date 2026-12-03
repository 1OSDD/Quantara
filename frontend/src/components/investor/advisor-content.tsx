import { Link } from '@tanstack/react-router'
import { ArrowRight, Info } from 'lucide-react'
import { useEffect, useId, useRef, useState, type ReactNode } from 'react'
import { MultiLineChart } from '@/components/charts/multi-line'
import { formatMetricValue } from '@/components/data/metric'
import { AllocationDonut, SEGMENT } from '@/components/investor/allocation'
import { Markdown } from '@/components/investor/markdown'
import { SeverityChip } from '@/components/investor/portfolio-summary'
import { AssetLogo } from '@/components/market/market-bits'
import { Button } from '@/components/ui/button'
import type { Schemas } from '@/lib/api/client'
import { cn } from '@/lib/cn'
import { useShock } from '@/lib/domain'
import { formatPercent, formatPrice } from '@/lib/format'

/**
 * Advisor 2.0 answer content: ordered blocks (text and visuals) as validated by the server
 * (backend/src/quantara/copilot/blocks.py). The model only chooses which view to show and which
 * evidence it refers to; every value drawn here comes from Quantara's engines through that
 * evidence. Nothing is computed from the model's text, and charts draw the given values only.
 */
export type ContentBlock = NonNullable<Schemas['AdvisorReply']['content']>[number]
type Unit = Schemas['MetricItem']['unit']
type Prov = Schemas['Provenance']

const KIND_TONE: Record<string, string> = {
  market: 'bg-surface-2 text-fg-muted',
  historical: 'bg-surface-2 text-fg-muted',
  estimate: 'bg-accent-weak text-accent',
  hypothetical: 'bg-warning-weak text-warning',
  policy: 'bg-surface-2 text-fg-muted',
  proposal: 'bg-accent-weak text-accent',
}

export function fmt(v: number | null | undefined, unit: Unit | 'text' | undefined, dp = 1): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return '—'
  switch (unit) {
    case 'pct':
      return formatPercent(v, { dp })
    case 'pct_signed':
      return formatPercent(v, { dp, signed: true })
    case 'usd':
      return formatPrice(v)
    case 'ratio':
      return v.toFixed(2)
    case 'years':
      return `${v.toLocaleString(undefined, { maximumFractionDigits: 1 })} yrs`
    case 'months':
      return `${v.toLocaleString(undefined, { maximumFractionDigits: 0 })} mo`
    case 'index':
      return formatPercent(v - 1, { dp: 0, signed: true })
    default:
      return v.toLocaleString(undefined, { maximumFractionDigits: 2 })
  }
}

function Provenance({ p }: { p: Prov }) {
  return (
    <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
      <span className={cn('rounded px-1.5 py-0.5 text-[0.6875rem] font-semibold tracking-wide uppercase', KIND_TONE[p.kind] ?? 'bg-surface-2 text-fg-muted')}>
        {p.label}
      </span>
      {p.window ? <span>{p.window}</span> : p.as_of ? <span>as of {p.as_of}</span> : null}
      {p.note ? <span className="text-fg-subtle">· {p.note}</span> : null}
    </span>
  )
}

function Card({ title, prov, children, footer, className }: { title: ReactNode; prov: Prov; children: ReactNode; footer?: ReactNode; className?: string }) {
  return (
    <figure data-advisor-block className={cn('my-3 overflow-hidden rounded-xl border border-line bg-surface shadow-[0_1px_2px_rgba(16,24,40,0.04)]', className)}>
      <header className="border-b border-line px-4 py-2.5">
        <figcaption className="text-dense font-semibold text-fg">{title}</figcaption>
      </header>
      <div className="min-w-0 px-4 py-3">{children}</div>
      <footer className="border-t border-line bg-surface-2/50 px-4 py-2 text-caption text-fg-muted">
        <Provenance p={prov} />
        {footer ? <div className="mt-1.5">{footer}</div> : null}
      </footer>
    </figure>
  )
}

function Stat({ label, value, tone, note }: { label: string; value: string; tone?: 'neg' | 'pos'; note?: string | null }) {
  return (
    <div className="min-w-0 rounded-lg bg-surface-2/60 px-3 py-2.5">
      <p className="truncate text-caption text-fg-muted" title={label}>
        {label}
      </p>
      <p className={cn('figure mt-0.5 text-[1.125rem] leading-tight font-semibold', tone === 'neg' ? 'text-negative' : tone === 'pos' ? 'text-positive' : 'text-fg')}>{value}</p>
      {note ? <p className="mt-0.5 line-clamp-2 text-caption text-fg-subtle">{note}</p> : null}
    </div>
  )
}

const signTone = (v: number | null | undefined, unit: Unit): 'neg' | 'pos' | undefined =>
  unit === 'pct_signed' && v !== null && v !== undefined ? (v < 0 ? 'neg' : v > 0 ? 'pos' : undefined) : undefined

/** Bars around zero when values can be negative, from zero otherwise. Value text is always shown. */
function Bars({ items, unit, label }: { items: Array<{ key: string; label: ReactNode; sub?: string | null; value: number | null }>; unit: Unit; label: string }) {
  const signed = items.some((i) => (i.value ?? 0) < 0)
  const max = Math.max(1e-9, ...items.map((i) => Math.abs(i.value ?? 0)))
  return (
    <ul aria-label={label} className="space-y-2">
      {items.map((r) => {
        const v = r.value ?? 0
        const w = `${(Math.abs(v) / max) * (signed ? 50 : 100)}%`
        return (
          <li key={r.key} className="grid grid-cols-[minmax(0,7rem)_minmax(0,1fr)_4.25rem] items-center gap-3 text-dense sm:grid-cols-[minmax(0,10rem)_minmax(0,1fr)_4.75rem]">
            <span className="min-w-0">
              <span className="flex items-center gap-1.5 truncate font-medium text-fg">{r.label}</span>
              {r.sub ? <span className="block truncate text-caption text-fg-subtle">{r.sub}</span> : null}
            </span>
            <span aria-hidden className="relative h-2.5 rounded-full bg-surface-2">
              {signed ? <span className="absolute inset-y-[-3px] left-1/2 w-px bg-line-strong" /> : null}
              {r.value !== null ? (
                <span
                  className={cn('absolute inset-y-0 rounded-full', v < 0 ? 'bg-negative' : signed ? 'bg-positive' : 'bg-accent')}
                  style={signed ? (v < 0 ? { right: '50%', width: w } : { left: '50%', width: w }) : { left: 0, width: w }}
                />
              ) : null}
            </span>
            <span className={cn('figure text-right font-medium', r.value === null ? 'text-fg-subtle' : signed && v < 0 ? 'text-negative' : 'text-fg')}>
              {fmt(r.value, signed && unit === 'pct' ? 'pct_signed' : unit)}
            </span>
          </li>
        )
      })}
    </ul>
  )
}

function MixStrip({ label, parts }: { label: string; parts: Array<{ symbol: string; w: number }> }) {
  return (
    <div className="flex items-center gap-3">
      <span className="w-20 shrink-0 truncate text-caption font-medium text-fg-muted">{label}</span>
      <span className="sr-only">{`${label}: ${parts.map((p) => `${p.symbol} ${formatPercent(p.w, { dp: 0 })}`).join(', ')}`}</span>
      <div aria-hidden className="flex h-3.5 min-w-0 flex-1 overflow-hidden rounded-full bg-surface-2">
        {parts.map((p, i) => (
          <span key={p.symbol} title={`${p.symbol} ${formatPercent(p.w)}`} className="h-full border-r border-surface last:border-r-0" style={{ width: `${p.w * 100}%`, background: SEGMENT[i % SEGMENT.length] }} />
        ))}
      </div>
    </div>
  )
}

/* ── Visual blocks ─────────────────────────────────────────────────────────────────────────── */

function Metrics({ b }: { b: Extract<ContentBlock, { type?: 'metrics' }> }) {
  return (
    <Card title={b.title} prov={b.provenance}>
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
        {b.items.map((m) => (
          <Stat key={m.label} label={m.label} value={m.value === null ? 'Not available' : fmt(m.value, m.unit)} tone={signTone(m.value, m.unit)} note={m.note} />
        ))}
      </div>
    </Card>
  )
}

function Allocation({ b }: { b: Extract<ContentBlock, { type?: 'allocation' }> }) {
  return (
    <Card title={b.title} prov={b.provenance}>
      <AllocationDonut
        label={`${b.title}: share of each investment`}
        centre={String(b.items.length)}
        centreLabel="holdings"
        items={b.items.map((h) => ({
          key: h.symbol,
          label: h.symbol,
          sub: h.amount_usd ? formatPrice(h.amount_usd) : undefined,
          weight: h.weight,
          icon: <AssetLogo item={{ symbol: h.symbol, name: h.symbol }} size="xs" />,
        }))}
      />
    </Card>
  )
}

function Exposure({ b }: { b: Extract<ContentBlock, { type?: 'exposure' }> }) {
  const max = Math.max(1e-9, b.limit ?? 0, ...b.items.map((i) => i.direct + (i.indirect ?? 0)))
  const unknown = b.unknown_weight ?? 0
  return (
    <Card
      title={b.title}
      prov={b.provenance}
      footer={
        unknown > 0 ? (
          <span>
            {formatPercent(unknown, { dp: 0 })} is in funds whose contents Quantara doesn’t have ({(b.unknown_funds ?? []).join(', ')}); it is not counted here.
          </span>
        ) : undefined
      }
    >
      <ul className="space-y-2" aria-label={b.title}>
        {b.items.map((i) => {
          const total = i.direct + (i.indirect ?? 0)
          return (
            <li key={i.label} className="grid grid-cols-[minmax(0,8rem)_minmax(0,1fr)_3.75rem] items-center gap-3 text-dense sm:grid-cols-[minmax(0,11rem)_minmax(0,1fr)_4rem]">
              <span className="truncate font-medium text-fg" title={i.label}>
                {i.label}
              </span>
              <span aria-hidden className="relative flex h-2.5 overflow-hidden rounded-full bg-surface-2">
                <span className="h-full bg-accent" style={{ width: `${(i.direct / max) * 100}%` }} />
                {i.indirect ? <span className="h-full bg-accent/40" style={{ width: `${(i.indirect / max) * 100}%` }} /> : null}
                {b.limit ? <span className="absolute inset-y-0 w-px bg-negative" style={{ left: `${(b.limit / max) * 100}%` }} /> : null}
              </span>
              <span className="figure text-right font-medium text-fg">{fmt(total, 'pct')}</span>
            </li>
          )
        })}
      </ul>
      <p className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-caption text-fg-muted">
        <span className="inline-flex items-center gap-1.5">
          <span aria-hidden className="size-2 rounded-sm bg-accent" /> held directly
        </span>
        {b.items.some((i) => i.indirect) ? (
          <span className="inline-flex items-center gap-1.5">
            <span aria-hidden className="size-2 rounded-sm bg-accent/40" /> through S&amp;P 500 funds
          </span>
        ) : null}
        {b.limit ? (
          <span className="inline-flex items-center gap-1.5">
            <span aria-hidden className="h-2.5 w-px bg-negative" /> your limit {fmt(b.limit, 'pct', 0)} (Quantara policy)
          </span>
        ) : null}
      </p>
    </Card>
  )
}

function BarsView({ b }: { b: Extract<ContentBlock, { type?: 'bars' }> }) {
  return (
    <Card title={b.title} prov={b.provenance}>
      <Bars
        label={b.title}
        unit={b.unit}
        items={b.items.map((i) => ({
          key: i.label,
          label: (
            <>
              {i.symbol ? <AssetLogo item={{ symbol: i.symbol, name: i.label }} size="xs" /> : null}
              <span className="truncate">{i.label}</span>
            </>
          ),
          sub: i.note,
          value: i.value ?? null,
        }))}
      />
    </Card>
  )
}

function Line({ b }: { b: Extract<ContentBlock, { type?: 'line' }> }) {
  const ok = b.series.filter((s) => s.points.length > 1)
  if (!ok.length) return null
  return (
    <Card title={b.title} prov={b.provenance}>
      <MultiLineChart
        height={210}
        label={b.title}
        format={(v) => fmt(v, b.unit, 0)}
        series={ok.map((s, i) => ({
          key: s.label,
          label: s.label,
          points: s.points as Array<[string, number]>,
          color: SEGMENT[i % SEGMENT.length] ?? 'var(--seg-1)',
          emphasis: i === 0,
          dashed: i > 0,
        }))}
      />
    </Card>
  )
}

function Table({ b }: { b: Extract<ContentBlock, { type?: 'table' }> }) {
  return (
    <Card title={b.title} prov={b.provenance}>
      <div className="-mx-4 overflow-x-auto px-4">
        <table className="w-full min-w-[22rem] text-dense">
          <thead>
            <tr className="text-left text-caption text-fg-subtle">
              {b.columns.map((c, i) => (
                <th key={c.key} scope="col" className={cn('py-1 pr-3 font-medium', i > 0 && 'text-right')}>
                  {c.label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {b.rows.map((r, n) => (
              <tr key={n}>
                {b.columns.map((c, i) => {
                  const v = r[c.key]
                  const text = typeof v === 'number' ? fmt(v, c.unit === 'text' ? undefined : c.unit) : (v ?? '—')
                  return i === 0 ? (
                    <th key={c.key} scope="row" className="py-1.5 pr-3 text-left font-medium text-fg">
                      {text}
                    </th>
                  ) : (
                    <td key={c.key} className={cn('figure py-1.5 pr-3 text-right', typeof v === 'number' && c.unit === 'pct_signed' && v < 0 ? 'text-negative' : 'text-fg')}>
                      {text}
                    </td>
                  )
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  )
}

function Heatmap({ b }: { b: Extract<ContentBlock, { type?: 'heatmap' }> }) {
  const n = b.labels.length
  const color = (v: number) => (v >= 0 ? `color-mix(in oklab, var(--negative) ${Math.round(v * 70)}%, var(--surface))` : `color-mix(in oklab, var(--positive) ${Math.round(-v * 70)}%, var(--surface))`)
  return (
    <Card title={b.title} prov={b.provenance} footer="1 = always moved together, 0 = unrelated, −1 = moved opposite. Darker red means less diversification.">
      <div className="-mx-4 overflow-x-auto px-4">
        <table className="mx-auto border-separate border-spacing-0.5 text-caption" aria-label={b.title}>
          <thead>
            <tr>
              <th scope="col">
                <span className="sr-only">Investment</span>
              </th>
              {b.labels.map((l) => (
                <th key={l} scope="col" className="figure px-1 pb-1 font-semibold text-fg-muted">
                  {l}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {b.matrix.map((row, i) => (
              <tr key={b.labels[i]}>
                <th scope="row" className="figure pr-2 text-right font-semibold text-fg-muted">
                  {b.labels[i]}
                </th>
                {row.slice(0, n).map((v, j) => (
                  <td key={j} className="figure size-11 min-w-11 rounded text-center font-medium text-fg" style={{ background: v === null ? undefined : color(v) }}>
                    {v === null ? '—' : v.toFixed(2)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  )
}

function Risk({ b }: { b: Extract<ContentBlock, { type?: 'risk' }> }) {
  return (
    <Card title={b.title} prov={b.provenance} footer={`${b.checks_run} checks run for a ${b.profile} profile.`}>
      {b.findings.length === 0 ? (
        <p className="text-body-sm text-fg-muted">None of the checks found a problem. That does not mean the portfolio cannot lose value.</p>
      ) : (
        <ul className="divide-y divide-line">
          {b.findings.map((f) => (
            <li key={`${f.rule_id}${f.title}`} className="flex gap-3 py-2.5 first:pt-0 last:pb-0">
              <span aria-hidden className={cn('mt-1.5 size-2 shrink-0 rounded-full', f.severity === 'high' ? 'bg-negative' : f.severity === 'medium' ? 'bg-warning' : 'bg-fg-subtle')} />
              <div className="min-w-0 flex-1">
                <p className="flex flex-wrap items-center gap-2 text-body-sm font-semibold text-fg">
                  {f.title}
                  <SeverityChip severity={f.severity} />
                </p>
                <p className="mt-0.5 text-dense text-fg-muted">{f.text}</p>
                {f.advice ? <p className="mt-1 text-dense text-fg">{f.advice}</p> : null}
              </div>
            </li>
          ))}
        </ul>
      )}
      {(b.notes ?? []).length ? (
        <ul className="mt-3 space-y-1 rounded-lg bg-surface-2/60 px-3 py-2 text-caption text-fg-muted">
          {(b.notes ?? []).map((n) => (
            <li key={n.rule_id} className="flex gap-1.5">
              <Info aria-hidden className="mt-0.5 size-3 shrink-0" />
              {n.text}
            </li>
          ))}
        </ul>
      ) : null}
    </Card>
  )
}

function BeforeAfter({ b, children }: { b: Extract<ContentBlock, { type?: 'before_after' }> | Extract<ContentBlock, { type?: 'proposal' }>; children?: ReactNode }) {
  const rows = b.rows
  const moves = rows.filter((r) => Math.abs(r.after - r.before) > 0.0005).sort((x, y) => Math.abs(y.after - y.before) - Math.abs(x.after - x.before))
  const beforeLabel = 'before_label' in b ? b.before_label : 'Now'
  const afterLabel = 'after_label' in b ? b.after_label : 'Proposed'
  const metrics = 'metrics' in b ? (b.metrics ?? []) : []
  return (
    <>
      {metrics.length ? (
        <div className="mb-4 grid grid-cols-2 gap-2 sm:grid-cols-3">
          {metrics.map((m) => (
            <div key={m.label} className="min-w-0 rounded-lg bg-surface-2/60 px-3 py-2.5">
              <p className="truncate text-caption text-fg-muted" title={m.label}>
                {m.label}
              </p>
              <p className="mt-0.5 flex items-baseline gap-1.5">
                <span className="figure text-dense text-fg-muted">{fmt(m.before, m.unit)}</span>
                <ArrowRight aria-hidden className="size-3 self-center text-fg-subtle" />
                <span className="figure text-[1.0625rem] font-semibold text-fg">{fmt(m.after, m.unit)}</span>
              </p>
            </div>
          ))}
        </div>
      ) : null}
      <div className="space-y-2">
        <MixStrip label={beforeLabel} parts={rows.filter((r) => r.before > 0).map((r) => ({ symbol: r.symbol, w: r.before }))} />
        <MixStrip label={afterLabel} parts={rows.filter((r) => r.after > 0).map((r) => ({ symbol: r.symbol, w: r.after }))} />
      </div>
      {moves.length ? (
        <ul className="mt-3 divide-y divide-line">
          {moves.slice(0, 7).map((r) => {
            const d = r.after - r.before
            const verb = r.before <= 0.0005 ? 'Add' : r.after <= 0.0005 ? 'Remove' : d > 0 ? 'More' : 'Less'
            return (
              <li key={r.symbol} className="flex items-center gap-2.5 py-1.5 text-dense">
                <AssetLogo item={{ symbol: r.symbol, name: r.symbol }} size="xs" />
                <span className="figure w-16 shrink-0 truncate font-semibold text-fg">{r.symbol}</span>
                <span className="figure flex flex-1 items-center gap-1 text-fg-muted">
                  {fmt(r.before, 'pct')} <ArrowRight aria-hidden className="size-3" /> <span className="font-semibold text-fg">{fmt(r.after, 'pct')}</span>
                </span>
                <span className={cn('rounded-md px-1.5 py-0.5 text-caption font-semibold whitespace-nowrap', d > 0 ? 'bg-positive-weak text-positive' : 'bg-negative-weak text-negative')}>
                  {verb} {fmt(Math.abs(d), 'pct')}
                </span>
              </li>
            )
          })}
          {moves.length > 7 ? <li className="py-1.5 text-caption text-fg-subtle">and {moves.length - 7} smaller changes</li> : null}
        </ul>
      ) : null}
      {children}
    </>
  )
}

function Scatter({ b }: { b: Extract<ContentBlock, { type?: 'scatter' | 'frontier' }> }) {
  const id = useId()
  const pts = b.points
  const curve = (b.curve ?? []) as Array<[number, number]>
  const xs = [...pts.map((p) => p.x), ...curve.map((c) => c[0]), 0]
  const ys = [...pts.map((p) => p.y), ...curve.map((c) => c[1]), 0]
  const [x0, x1] = [Math.min(...xs), Math.max(...xs) * 1.08 || 1]
  const [y0, y1] = [Math.min(...ys), Math.max(...ys) * 1.1 || 1]
  const W = 520
  const H = 260
  const P = { l: 44, r: 12, t: 12, b: 34 }
  const sx = (v: number) => P.l + ((v - x0) / (x1 - x0 || 1)) * (W - P.l - P.r)
  const sy = (v: number) => P.t + (1 - (v - y0) / (y1 - y0 || 1)) * (H - P.t - P.b)
  const path = curve.map((c, i) => `${i ? 'L' : 'M'}${sx(c[0]).toFixed(1)},${sy(c[1]).toFixed(1)}`).join('')
  return (
    <Card title={b.title} prov={b.provenance} footer={b.type === 'frontier' ? 'The line is the best estimated return for each level of risk, within your limits.' : undefined}>
      <svg viewBox={`0 0 ${W} ${H}`} className="h-auto w-full" role="img" aria-labelledby={`${id}-t`}>
        <title id={`${id}-t`}>{`${b.title}: ${pts.map((p) => `${p.label} ${b.x_label} ${fmt(p.x, 'pct')}, ${b.y_label} ${fmt(p.y, 'pct_signed')}`).join('; ')}`}</title>
        <line x1={P.l} x2={W - P.r} y1={sy(0)} y2={sy(0)} className="stroke-line" />
        <line x1={P.l} x2={P.l} y1={P.t} y2={H - P.b} className="stroke-line" />
        {[y0, (y0 + y1) / 2, y1].map((t) => (
          <text key={t} x={P.l - 6} y={sy(t) + 4} textAnchor="end" className="fill-fg-subtle text-[11px]">
            {fmt(t, 'pct', 0)}
          </text>
        ))}
        {[x0, (x0 + x1) / 2, x1].map((t) => (
          <text key={t} x={sx(t)} y={H - P.b + 16} textAnchor="middle" className="fill-fg-subtle text-[11px]">
            {fmt(t, 'pct', 0)}
          </text>
        ))}
        <text x={(W + P.l) / 2} y={H - 4} textAnchor="middle" className="fill-fg-muted text-[11px]">
          {b.x_label}
        </text>
        {path ? <path d={path} fill="none" className="stroke-accent" strokeWidth={2} /> : null}
        {pts.map((p, i) => (
          <g key={p.label}>
            <circle cx={sx(p.x)} cy={sy(p.y)} r={p.highlight ? 6 : 4.5} style={{ fill: SEGMENT[i % SEGMENT.length] }} className="stroke-surface" strokeWidth={1.5} />
            <text x={sx(p.x) + 8} y={sy(p.y) + 4} className={cn('text-[11px]', p.highlight ? 'fill-fg font-semibold' : 'fill-fg-muted')}>
              {p.label}
            </text>
          </g>
        ))}
      </svg>
      <p className="text-caption text-fg-subtle">Vertical: {b.y_label}</p>
    </Card>
  )
}

function Scenario({ b }: { b: Extract<ContentBlock, { type?: 'scenario' }> }) {
  const rows = [...b.rows].filter((r) => r.contribution !== null).sort((x, y) => Math.abs(y.contribution ?? 0) - Math.abs(x.contribution ?? 0)).slice(0, 7)
  const moves = Object.entries(b.moves ?? {})
  return (
    <Card title={b.title} prov={b.provenance} footer="Based on how these investments moved together in the past.">
      <div className="flex flex-wrap items-end gap-x-6 gap-y-2">
        <div>
          <p className="text-caption text-fg-muted">Estimated change for the portfolio</p>
          <p className={cn('figure text-[1.75rem] leading-none font-semibold', (b.total ?? 0) < 0 ? 'text-negative' : 'text-fg')}>{fmt(b.total, 'pct_signed')}</p>
        </div>
        {b.low !== null && b.high !== null ? (
          <p className="text-dense text-fg-muted">
            Likely range <span className="figure font-medium text-fg">{fmt(b.low, 'pct_signed')}</span> to <span className="figure font-medium text-fg">{fmt(b.high, 'pct_signed')}</span>
          </p>
        ) : null}
      </div>
      {moves.length ? (
        <div className="mt-3 grid grid-cols-2 gap-2">
          <Stat label={`Asked move (${moves.map(([s, m]) => `${s} ${fmt(m, 'pct_signed', 0)}`).join(', ')})`} value={fmt(b.direct, 'pct_signed')} tone={(b.direct ?? 0) < 0 ? 'neg' : undefined} note="Direct effect of the move you asked about" />
          <Stat label="Knock-on effect (modelled)" value={fmt(b.knock_on, 'pct_signed')} tone={(b.knock_on ?? 0) < 0 ? 'neg' : undefined} note="Other holdings moving with it, from past correlations" />
        </div>
      ) : null}
      {rows.length ? (
        <div className="mt-4">
          <p className="mb-2 text-caption font-medium text-fg-muted">Effect of each holding on the portfolio</p>
          <Bars
            label="Contribution of each holding"
            unit="pct_signed"
            items={rows.map((r) => ({
              key: r.symbol,
              label: (
                <>
                  <AssetLogo item={{ symbol: r.symbol, name: r.symbol }} size="xs" />
                  {r.symbol}
                </>
              ),
              sub: `${r.direct ? 'your move' : 'knock-on'} ${fmt(r.change, 'pct_signed', 0)}`,
              value: r.contribution,
            }))}
          />
        </div>
      ) : null}
    </Card>
  )
}

/** A slider that re-runs Quantara's scenario engine for a different move (debounced). */
function ScenarioControl({ b }: { b: Extract<ContentBlock, { type?: 'scenario_control' }> }) {
  const sliderId = useId()
  const shock = useShock(b.portfolio_id)
  const [move, setMove] = useState(b.initial)
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null)
  const { mutate } = shock
  useEffect(() => {
    if (move === b.initial) return
    if (timer.current) clearTimeout(timer.current)
    timer.current = setTimeout(() => mutate({ shocks: { [b.symbol]: move }, lookback: (b.lookback ?? '3Y') as '1Y' | '3Y' | '5Y' }), 350)
    return () => {
      if (timer.current) clearTimeout(timer.current)
    }
  }, [move, b.initial, b.symbol, b.lookback, mutate])
  const view = move === b.initial ? null : shock.data
  const total = view ? (view.portfolio?.value ?? null) : b.total
  const min = b.minimum ?? -0.5
  const max = b.maximum ?? 0.5
  return (
    <Card title={b.title} prov={view ? { ...b.provenance, as_of: view.end ?? b.provenance.as_of, note: 'Re-run by Quantara’s scenario model for this move' } : b.provenance}>
      <div>
        <div className="flex items-baseline justify-between text-dense text-fg-muted">
          <label htmlFor={sliderId}>
            If <span className="figure font-semibold text-fg">{b.symbol}</span> moved
          </label>
          <span className={cn('figure text-body font-semibold', move < 0 ? 'text-negative' : 'text-positive')}>{fmt(move, 'pct_signed', 0)}</span>
        </div>
        <input
          id={sliderId}
          type="range"
          min={Math.round(min * 100)}
          max={Math.round(max * 100)}
          step={1}
          value={Math.round(move * 100)}
          onChange={(e) => setMove(Number(e.currentTarget.value) / 100)}
          className="mt-2 h-11 w-full cursor-pointer accent-[var(--accent)]"
          aria-valuetext={`${b.symbol} ${fmt(move, 'pct_signed', 0)}`}
        />
      </div>
      <div className="mt-1 flex items-end justify-between gap-3" aria-live="polite">
        <div>
          <p className="text-caption text-fg-muted">Estimated change for the portfolio</p>
          <p className={cn('figure text-[1.5rem] leading-none font-semibold', (total ?? 0) < 0 ? 'text-negative' : 'text-fg', shock.isPending && 'opacity-50')}>{fmt(total, 'pct_signed')}</p>
        </div>
        {view?.low && view.high ? (
          <p className="text-caption text-fg-muted">
            Range {formatMetricValue(view.low, { signed: true })} to {formatMetricValue(view.high, { signed: true })}
          </p>
        ) : null}
        {shock.isError ? <p className="text-caption text-negative">Couldn’t re-run the what-if.</p> : null}
      </div>
    </Card>
  )
}

function Rule({ b }: { b: Extract<ContentBlock, { type?: 'rule' }> }) {
  const values = Object.entries(b.values ?? {})
  return (
    <Card title={b.heading} prov={b.provenance}>
      {/* b.title is the rule's technical id: kept for the Intelligence Lab, not shown to investors. */}
      <Markdown text={b.body} className="text-body-sm" />
      {values.length ? (
        <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-1 text-dense sm:grid-cols-3">
          {values.map(([k, v]) => (
            <div key={k} className="flex justify-between gap-2 border-b border-line py-1">
              <dt className="truncate text-fg-muted">{k.replaceAll('_', ' ')}</dt>
              <dd className="figure font-medium text-fg">{typeof v === 'number' ? (v <= 1 && v >= -1 ? fmt(v, 'pct', 0) : fmt(v, 'number')) : v}</dd>
            </div>
          ))}
        </dl>
      ) : null}
    </Card>
  )
}

function Proposal({ b }: { b: Extract<ContentBlock, { type?: 'proposal' }> }) {
  return (
    <Card title={b.title} prov={b.provenance} className="border-accent/50">
      <BeforeAfter b={b}>
        <div className="mt-4 flex flex-wrap items-center gap-3">
          <Button size="sm" variant="primary" asChild>
            <Link to="/portfolios/$portfolioId" params={{ portfolioId: b.portfolio_id }}>
              Review and decide
            </Link>
          </Button>
          <span className="text-dense text-fg-muted">Status: {b.status}. Nothing changes until you approve it.</span>
        </div>
      </BeforeAfter>
    </Card>
  )
}

export function ContentView({ block, highlight }: { block: ContentBlock; highlight?: string[] }) {
  switch (block.type) {
    case 'text':
    case undefined:
      return 'markdown' in block ? <Markdown text={block.markdown} highlight={highlight} className="max-w-[68ch]" /> : null
    case 'metrics':
      return <Metrics b={block} />
    case 'allocation':
      return <Allocation b={block} />
    case 'exposure':
      return <Exposure b={block} />
    case 'bars':
      return <BarsView b={block} />
    case 'line':
      return <Line b={block} />
    case 'table':
      return <Table b={block} />
    case 'heatmap':
      return <Heatmap b={block} />
    case 'risk':
      return <Risk b={block} />
    case 'before_after':
      return (
        <Card title={block.title} prov={block.provenance}>
          <BeforeAfter b={block} />
        </Card>
      )
    case 'scatter':
    case 'frontier':
      return <Scatter b={block} />
    case 'scenario':
      return <Scenario b={block} />
    case 'scenario_control':
      return <ScenarioControl b={block} />
    case 'rule':
      return <Rule b={block} />
    case 'proposal':
      return <Proposal b={block} />
    default:
      // A block type this version doesn't know (e.g. a newer server): skip it, never crash.
      return null
  }
}
