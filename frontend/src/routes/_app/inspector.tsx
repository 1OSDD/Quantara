import { useQuery } from '@tanstack/react-query'
import { Link, createFileRoute } from '@tanstack/react-router'
import { ScanSearch } from 'lucide-react'
import { useState } from 'react'
import { EmptyState, ErrorState, PageHeader } from '@/components/states/states'
import { Button } from '@/components/ui/button'
import { Badge, Panel, PanelHeader, Skeleton } from '@/components/ui/primitives'
import { requireLab } from '@/lib/access'
import { cn } from '@/lib/cn'
import { traceQuery, tracesQuery, useWhyNot } from '@/lib/domain'
import { formatTimestamp } from '@/lib/format'

export const Route = createFileRoute('/_app/inspector')({
  beforeLoad: requireLab,
  validateSearch: (s: Record<string, unknown>): { trace?: string } => ({
    trace: typeof s.trace === 'string' && s.trace ? s.trace : undefined,
  }),
  component: InspectorPage,
})

type Json = Record<string, unknown>
const asList = (v: unknown): Json[] => (Array.isArray(v) ? (v as Json[]) : [])

function ProofNode({ node, depth = 0 }: { node: Json; depth?: number }) {
  const kids = asList(node.children)
  return (
    <li className={cn(depth > 0 && 'border-l border-line pl-3')}>
      <p className="font-mono text-caption">
        <span className={cn(node.status === 'rule' ? 'text-accent' : node.status === 'fact' ? 'text-fg' : 'text-warning')}>
          {String(node.goal)}
        </span>
        {node.rule ? <span className="text-fg-subtle"> ← {String(node.rule)}</span> : null}
        {node.status === 'fact' ? <span className="text-fg-subtle"> (fact)</span> : null}
      </p>
      {kids.length ? (
        <ul className="mt-1 space-y-1">
          {kids.map((k, i) => (
            <ProofNode key={i} node={k} depth={depth + 1} />
          ))}
        </ul>
      ) : null}
    </li>
  )
}

function WhyNot({ traceId }: { traceId: string }) {
  const [rule, setRule] = useState('')
  const m = useWhyNot()
  return (
    <div className="space-y-2 p-5">
      <form
        className="flex flex-wrap gap-2"
        onSubmit={(e) => {
          e.preventDefault()
          if (rule.trim()) m.mutate({ trace_id: traceId, rule_id: rule.trim() })
        }}
      >
        <label className="flex-1">
          <span className="sr-only">Rule id</span>
          <input
            value={rule}
            onChange={(e) => setRule(e.target.value)}
            placeholder="Rule id, e.g. RSK-CONC-001"
            className="h-9 w-full rounded-[var(--radius-control)] border border-line bg-surface px-3 font-mono text-dense text-fg"
          />
        </label>
        <Button type="submit" size="sm" disabled={m.isPending}>
          Why not?
        </Button>
      </form>
      {m.isError ? <ErrorState error={m.error} title="Couldn't explain" /> : null}
      {m.data ? (
        <pre className="overflow-x-auto rounded-[var(--radius-control)] bg-surface-2 p-3 font-mono text-caption text-fg">
          {JSON.stringify(m.data, null, 2)}
        </pre>
      ) : null}
    </div>
  )
}

function TraceView({ id }: { id: string }) {
  const q = useQuery(traceQuery(id))
  if (q.isError) return <ErrorState error={q.error} title="Couldn't load the trace" />
  if (q.isPending) return <Skeleton className="h-96 w-full" />
  const t = q.data
  const tr = t.trace as Json
  const cycles = asList(tr.cycles)
  return (
    <div className="space-y-4">
      <Panel>
        <PanelHeader
          title={`${t.engine === 'forward' ? 'Forward' : 'Backward'} chaining · ${t.subject_type}`}
          description={`${formatTimestamp(t.created_at)} · rule base ${t.rulebase_ref} · policy ${t.policy_ref ?? '—'}`}
        />
        <div className="flex flex-wrap gap-2 px-5 py-3">
          {Array.isArray(tr.strategy) ? <Badge>strategy: {(tr.strategy as string[]).join(' → ')}</Badge> : null}
          {tr.duration_ms !== undefined ? <Badge>{String(tr.duration_ms)} ms</Badge> : null}
          <Badge>{asList(tr.initial_facts).length} initial facts</Badge>
          {t.engine === 'forward' ? <Badge>{cycles.length} cycles</Badge> : null}
        </div>
      </Panel>

      {t.engine === 'backward' ? (
        <Panel>
          <PanelHeader title="Proof tree" description={`Goal ${String(tr.goal)} · bindings ${JSON.stringify(tr.bindings)}`} />
          <ul className="space-y-1 p-5">{tr.proof ? <ProofNode node={tr.proof as Json} /> : null}</ul>
        </Panel>
      ) : (
        <Panel>
          <PanelHeader title="Match–select–fire cycles" description="Conflict set, the selected rule and why it won, and derived facts." />
          <ol className="divide-y divide-line">
            {cycles.map((c) => {
              const sel = c.selected as Json
              return (
                <li key={String(c.n)} className="space-y-1.5 px-5 py-3">
                  <p className="text-dense text-fg">
                    <span className="font-mono text-fg-subtle">#{String(c.n)}</span>{' '}
                    <span className="font-mono font-medium text-accent">{String(sel.rule)}</span>{' '}
                    <span className="font-mono text-caption text-fg-muted">{JSON.stringify(sel.bindings)}</span>
                  </p>
                  <p className="text-caption text-fg-muted">Why selected: {String(sel.reason)}</p>
                  <p className="text-caption text-fg-subtle">
                    Conflict set ({asList(c.conflict_set).length}): {asList(c.conflict_set).map((a) => String(a.rule)).join(', ')}
                  </p>
                  {asList(c.derived).map((d) => (
                    <p key={String(d.fact)} className="font-mono text-caption text-positive">
                      + {String(d.fact)}
                    </p>
                  ))}
                  {asList(c.suppressed).map((s, i) => (
                    <p key={i} className="font-mono text-caption text-warning">
                      ⊘ {String(s.rule)} on {String(s.subject)} ({String(s.reason)})
                    </p>
                  ))}
                </li>
              )
            })}
          </ol>
        </Panel>
      )}

      {t.engine === 'forward' ? (
        <Panel>
          <PanelHeader title="Why not?" description="Which condition stopped a rule from firing in this run." />
          <WhyNot traceId={t.id} />
        </Panel>
      ) : null}

      <Panel>
        <PanelHeader title="Initial working memory" />
        <ul className="grid gap-x-6 gap-y-0.5 p-5 font-mono text-caption text-fg-muted md:grid-cols-2">
          {asList(tr.initial_facts).map((f, i) => (
            <li key={i} className="truncate">
              {String(f.fact)} <span className="text-fg-subtle">[{String(f.source)}]</span>
            </li>
          ))}
        </ul>
      </Panel>
    </div>
  )
}

function InspectorPage() {
  const { trace } = Route.useSearch()
  const q = useQuery(tracesQuery)
  return (
    <>
      <PageHeader title="Inspector" description="Inference traces from the risk and profiling rule bases." />
      <div className="grid gap-4 xl:grid-cols-[22rem_minmax(0,1fr)]">
        <Panel>
          <PanelHeader title="Recent traces" />
          {q.isError ? (
            <ErrorState error={q.error} title="Couldn't load traces" className="m-4" />
          ) : q.isPending ? (
            <Skeleton className="m-5 h-40" />
          ) : q.data.length === 0 ? (
            <EmptyState icon={ScanSearch} title="No traces yet">
              Traces appear when an investor opens a portfolio's risk check or saves a profile.
            </EmptyState>
          ) : (
            <ul className="max-h-[70vh] divide-y divide-line overflow-y-auto">
              {q.data.map((t) => (
                <li key={t.id}>
                  <Link
                    to="/inspector"
                    search={{ trace: t.id }}
                    className={cn('block px-5 py-2.5 hover:bg-surface-2/60', trace === t.id && 'bg-surface-2')}
                  >
                    <p className="text-dense text-fg">
                      {t.engine} · {t.subject_type}
                    </p>
                    <p className="text-caption text-fg-muted">{formatTimestamp(t.created_at)}</p>
                    <p className="truncate font-mono text-caption text-fg-subtle">
                      {Array.isArray(t.summary.findings)
                        ? (t.summary.findings as string[]).join(', ') || 'no findings'
                        : String(t.summary.profile ?? '')}
                    </p>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </Panel>
        {trace ? (
          <TraceView id={trace} />
        ) : (
          <Panel>
            <EmptyState icon={ScanSearch} title="Select a trace" />
          </Panel>
        )}
      </div>
    </>
  )
}
