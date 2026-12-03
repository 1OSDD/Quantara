import { useQuery } from '@tanstack/react-query'
import { createFileRoute } from '@tanstack/react-router'
import { Play } from 'lucide-react'
import { useState } from 'react'
import { ErrorState, PageHeader } from '@/components/states/states'
import { Button } from '@/components/ui/button'
import { Panel, PanelHeader, Skeleton } from '@/components/ui/primitives'
import { requireLab } from '@/lib/access'
import { cn } from '@/lib/cn'
import { labAgentsQuery, labMonitoringQuery, portfoliosQuery, useReview, useRunMonitoring } from '@/lib/domain'
import { formatTimestamp } from '@/lib/format'

export const Route = createFileRoute('/_app/agents')({
  beforeLoad: requireLab,
  component: AgentsPage,
})

interface Spec {
  key: string
  name: string
  plain_name: string
  architecture: string
  anchors: string
  performance: string[]
  environment: string
  actuators: string[]
  sensors: string[]
  environment_type: Record<string, string>
  learning: string
  oversight: string
}

const LAYERS = [
  ['Data', 'Provider adapters, validation, freshness and provenance'],
  ['Model', 'Pure engines: analytics, optimisation, CSP, scenarios, backtests'],
  ['Knowledge', 'Fact base, production rules, forward/backward chaining, frames, semantic net'],
  ['Decision', 'Alternatives, utility scoring, feasibility (CSP), explanations'],
  ['Action', 'Proposals and alerts only; every change needs explicit approval'],
  ['Governance', 'RBAC, versioned policies, hash-chained decision records, audit'],
]

function AgentCard({ s }: { s: Spec }) {
  return (
    <Panel className="p-5">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h3 className="font-display text-[1.5rem] leading-none">{s.name}</h3>
        <span className="figure text-caption text-fg-subtle">{s.key}</span>
      </div>
      <p className="mt-1.5 text-dense text-accent">{s.architecture}</p>
      <p className="figure mt-0.5 text-caption text-fg-subtle">Course anchor: {s.anchors}</p>
      <dl className="mt-4 grid gap-x-6 gap-y-3 text-dense sm:grid-cols-2">
        {(
          [
            ['Performance', s.performance.join(' · ')],
            ['Environment', s.environment],
            ['Actuators', s.actuators.join(' · ')],
            ['Sensors', s.sensors.join(' · ')],
          ] as const
        ).map(([k, v]) => (
          <div key={k}>
            <dt className="eyebrow !text-[0.625rem]">{k}</dt>
            <dd className="mt-0.5 text-fg">{v}</dd>
          </div>
        ))}
      </dl>
      <div className="mt-4 flex flex-wrap gap-1.5">
        {Object.entries(s.environment_type).map(([k, v]) => (
          <span key={k} className="rounded-md bg-surface-2 px-2 py-0.5 text-caption text-fg-muted">
            {k}: <span className="text-fg">{v}</span>
          </span>
        ))}
      </div>
      <p className="mt-3 text-dense text-fg-muted">
        <span className="font-semibold text-fg">Learning.</span> {s.learning}
      </p>
      <p className="mt-1 text-dense text-fg-muted">
        <span className="font-semibold text-fg">Oversight.</span> {s.oversight}
      </p>
    </Panel>
  )
}

function Coordination() {
  const portfolios = useQuery(portfoliosQuery)
  const [id, setId] = useState<string>('')
  const active = id || portfolios.data?.[0]?.id || ''
  const review = useReview(active)
  return (
    <Panel>
      <PanelHeader
        title="Coordination trace"
        description="Run the Orchestrator's plan on one of your portfolios and see the typed messages on the blackboard and the meta-rules that chose the plan."
        actions={
          portfolios.data && portfolios.data.length > 0 ? (
            <div className="flex items-center gap-2">
              <select
                aria-label="Portfolio"
                value={active}
                onChange={(e) => setId(e.target.value)}
                className="h-8 rounded-full border border-line bg-surface px-3 text-dense"
              >
                {portfolios.data.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
              <Button size="sm" variant="primary" onClick={() => review.mutate()} disabled={!active || review.isPending}>
                <Play aria-hidden /> Run
              </Button>
            </div>
          ) : null
        }
      />
      <div className="px-5 pb-5">
        {portfolios.data?.length === 0 ? (
          <p className="text-dense text-fg-muted">This account has no portfolios; create one to trace a review.</p>
        ) : null}
        {review.isError ? <ErrorState error={review.error} title="The review failed" /> : null}
        {review.data ? (
          <div className="grid gap-6 lg:grid-cols-[1fr_1.4fr]">
            <div>
              <p className="eyebrow">Plan</p>
              <p className="figure mt-1 text-body-sm">{review.data.plan}</p>
              <p className="eyebrow mt-4">Meta-rules fired</p>
              <ul className="figure mt-1 space-y-1 text-dense">
                {(review.data.meta_rules ?? []).map((m) => (
                  <li key={m}>{m}</li>
                ))}
              </ul>
              <p className="eyebrow mt-4">Decision record</p>
              <p className="figure mt-1 text-dense break-all">{review.data.record_id ?? '—'}</p>
            </div>
            <ol className="max-h-[28rem] space-y-2 overflow-y-auto" aria-label="Blackboard messages" tabIndex={0}>
              {(review.data.messages ?? []).map((m) => (
                <li key={m.seq} className="rounded-lg border border-line px-3 py-2 text-dense">
                  <p className="figure text-caption text-fg-subtle">
                    #{m.seq} {m.sender} → {m.receiver} · <span className="text-accent">{m.performative}</span>
                  </p>
                  <p className="text-fg">{m.content}</p>
                </li>
              ))}
            </ol>
          </div>
        ) : null}
      </div>
    </Panel>
  )
}

function Learning() {
  const q = useQuery(labMonitoringQuery)
  const run = useRunMonitoring()
  const d = q.data as
    | {
        policy: { id: string; version: string; data: Record<string, unknown> }
        your_thresholds: Record<string, number>
        learned_thresholds: Array<{ kind: string; value: number; updates: number; updated_at: string }>
        stats: Record<string, number>
        learning_log: Array<Record<string, unknown>>
      }
    | undefined
  return (
    <Panel>
      <PanelHeader
        title="Monitoring agent · learning element"
        description="Thresholds adapt to feedback (critic) and to labelled outcomes, clipped to the policy's safety bounds. Every update is a decision record."
        actions={
          <Button size="sm" onClick={() => run.mutate()} disabled={run.isPending}>
            <Play aria-hidden /> Run monitoring now
          </Button>
        }
      />
      <div className="px-5 pb-5">
        {q.isPending ? <Skeleton className="h-32 w-full" /> : null}
        {q.isError ? <ErrorState error={q.error} title="Monitoring state unavailable" /> : null}
        {run.data ? (
          <p className="mb-3 text-dense text-fg-muted">
            Checked {run.data.portfolios} portfolios, raised {run.data.raised} alerts, labelled {run.data.labelled} outcomes.
          </p>
        ) : null}
        {d ? (
          <div className="grid gap-6 lg:grid-cols-3">
            <div>
              <p className="eyebrow">Policy</p>
              <p className="figure mt-1 text-dense">
                {d.policy.id} v{d.policy.version}
              </p>
              <p className="mt-1 text-caption text-fg-subtle">Quantara policy assumption</p>
              <p className="eyebrow mt-4">Stats (all users)</p>
              <dl className="figure mt-1 space-y-0.5 text-dense">
                {Object.entries(d.stats).map(([k, v]) => (
                  <div key={k} className="flex justify-between gap-4">
                    <dt className="text-fg-muted">{k}</dt>
                    <dd>{v}</dd>
                  </div>
                ))}
              </dl>
            </div>
            <div>
              <p className="eyebrow">Learned thresholds</p>
              {d.learned_thresholds.length === 0 ? (
                <p className="mt-1 text-dense text-fg-muted">No feedback yet; defaults apply.</p>
              ) : (
                <ul className="figure mt-1 space-y-0.5 text-dense">
                  {d.learned_thresholds.map((t, i) => (
                    <li key={i}>
                      {t.kind} = {t.value.toFixed(4)} ({t.updates} updates)
                    </li>
                  ))}
                </ul>
              )}
              <p className="eyebrow mt-4">Your thresholds</p>
              <ul className="figure mt-1 space-y-0.5 text-dense">
                {Object.entries(d.your_thresholds).map(([k, v]) => (
                  <li key={k}>
                    {k} = {Number(v).toFixed(4)}
                  </li>
                ))}
              </ul>
            </div>
            <div>
              <p className="eyebrow">Learning log</p>
              {d.learning_log.length === 0 ? (
                <p className="mt-1 text-dense text-fg-muted">No updates recorded yet.</p>
              ) : (
                <ol className="mt-1 max-h-56 space-y-1 overflow-y-auto text-caption" tabIndex={0} aria-label="Learning log">
                  {d.learning_log.map((e, i) => (
                    <li key={i} className="figure rounded border border-line px-2 py-1">
                      {formatTimestamp(String(e.at ?? ''))} · {String(e.kind ?? '')} {Number(e.old ?? 0).toFixed(3)} →{' '}
                      {Number(e.new ?? 0).toFixed(3)} · {String(e.reason ?? e.signal ?? '')}
                    </li>
                  ))}
                </ol>
              )}
            </div>
          </div>
        ) : null}
      </div>
    </Panel>
  )
}

function AgentsPage() {
  const q = useQuery(labAgentsQuery)
  const specs = (q.data ?? []) as unknown as Spec[]
  return (
    <>
      <PageHeader
        eyebrow="Intelligence Lab"
        title="Architecture and agents"
        description="Quantara is a hybrid agentic IDSS: six IDSS layers, seven agents with PEAS descriptions, a blackboard for typed messages, and human approval for every change."
      />
      <div className="space-y-8">
        <Panel className="overflow-hidden">
          <ol className="grid sm:grid-cols-2 xl:grid-cols-6">
            {LAYERS.map(([name, text], i) => (
              <li key={name} className={cn('border-line p-4', 'border-b sm:border-r xl:border-b-0')}>
                <span className="figure text-caption text-accent">0{i + 1}</span>
                <p className="font-display text-[1.3rem] leading-tight">{name}</p>
                <p className="mt-1 text-caption text-fg-muted">{text}</p>
              </li>
            ))}
          </ol>
          <p className="border-t border-line px-4 py-2 text-caption text-fg-subtle">
            Layers after the Agents deck p8 and the KR deck p3 (docs/ARCHITECTURE.md). The LLM sits outside the decision
            loop: it explains and proposes structured intents; engines compute every number.
          </p>
        </Panel>
        <section>
          <h2 className="mb-3 border-b border-rule pb-2 font-display text-[1.75rem] leading-none">Agents (PEAS)</h2>
          {q.isPending ? <Skeleton className="h-64 w-full" /> : null}
          {q.isError ? <ErrorState error={q.error} title="Agent specifications unavailable" /> : null}
          <div className="grid gap-4 xl:grid-cols-2">
            {specs.map((s) => (
              <AgentCard key={s.key} s={s} />
            ))}
          </div>
        </section>
        <Coordination />
        <Learning />
      </div>
    </>
  )
}
