import { CircleAlert, CircleCheck, Info, TriangleAlert } from 'lucide-react'
import type { DataIssue } from '@/components/data/data-status'
import { Badge } from '@/components/ui/primitives'
import { cn } from '@/lib/cn'
import { SEVERITY_LABEL, type RiskInsight, type RiskView } from '@/lib/domain'

const TONE = {
  high: { icon: CircleAlert, cls: 'text-negative', tone: 'negative' },
  medium: { icon: TriangleAlert, cls: 'text-warning', tone: 'warning' },
  low: { icon: Info, cls: 'text-info', tone: 'info' },
  info: { icon: Info, cls: 'text-fg-muted', tone: 'neutral' },
} as const

function InsightRow({ item }: { item: RiskInsight }) {
  const t = TONE[(item.severity as keyof typeof TONE) ?? 'info'] ?? TONE.info
  return (
    <li className="flex gap-3 px-5 py-4">
      <t.icon aria-hidden className={cn('mt-0.5 size-5 shrink-0', t.cls)} strokeWidth={1.75} />
      <div className="min-w-0 space-y-1">
        <div className="flex flex-wrap items-center gap-2">
          <p className="text-body-sm font-medium text-fg">{item.title}</p>
          <Badge tone={t.tone}>{SEVERITY_LABEL[item.severity] ?? item.severity}</Badge>
        </div>
        <p className="text-dense text-fg-muted">{item.text}</p>
        {item.advice ? <p className="text-dense text-fg">{item.advice}</p> : null}
      </div>
    </li>
  )
}

/** Data notes and limits from a diagnosis, for the page-level DataNotice. */
export function dataIssues(diagnosis: RiskView['diagnosis']): DataIssue[] {
  // Notes from the same rule (e.g. one out-of-date price per holding) become one line.
  const byRule = new Map<string, RiskInsight[]>()
  for (const n of diagnosis.data_notes) byRule.set(n.rule_id, [...(byRule.get(n.rule_id) ?? []), n])
  const grouped: DataIssue[] = [...byRule.entries()].map(([rule, notes]) => {
    const first = notes[0]!
    // Material: the rule says the figures themselves may be off (missing or materially old prices).
    const material = first.severity === 'medium' || first.severity === 'high'
    if (notes.length === 1) return { key: rule, title: first.title, text: first.text, material }
    const subjects = notes.map((n) => n.subject).filter(Boolean)
    return {
      key: rule,
      material,
      title: `${first.title} (${notes.length})`,
      text: subjects.length ? `Affects ${subjects.join(', ')}. ${first.advice ?? ''}`.trim() : first.text,
    }
  })
  return [...grouped, ...diagnosis.limited.map((m, i) => ({ key: `limited-${i}`, title: 'Limited history', text: m }))]
}

/** Plain-language findings from the risk rules; technical details live in the Inspector. */
export function RiskInsights({ diagnosis }: { diagnosis: RiskView['diagnosis'] }) {
  const { insights } = diagnosis
  return (
    <div>
      {diagnosis.profile_is_default ? (
        <p className="border-b border-line bg-surface-2 px-5 py-2.5 text-dense text-fg-muted">
          These checks assume a <strong className="font-medium text-fg">{diagnosis.profile_label}</strong> investor
          because you haven't completed your profile yet.
        </p>
      ) : (
        <p className="border-b border-line px-5 py-2.5 text-dense text-fg-muted">
          Checked against your <strong className="font-medium text-fg">{diagnosis.profile_label}</strong> profile.
        </p>
      )}
      {insights.length === 0 ? (
        <div className="flex gap-3 px-5 py-4">
          <CircleCheck aria-hidden className="mt-0.5 size-5 shrink-0 text-positive" strokeWidth={1.75} />
          <p className="text-dense text-fg-muted">
            None of Quantara's {diagnosis.checks_run} risk checks found a problem. That doesn't mean the portfolio
            can't lose value.
          </p>
        </div>
      ) : (
        <ul className="divide-y divide-line">
          {insights.map((i) => (
            <InsightRow key={`${i.rule_id}-${i.subject ?? ''}`} item={i} />
          ))}
        </ul>
      )}
      <p className="border-t border-line px-5 py-2.5 text-caption text-fg-subtle">{diagnosis.assumption}</p>
    </div>
  )
}
