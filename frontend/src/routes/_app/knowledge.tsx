import { useQuery } from '@tanstack/react-query'
import { createFileRoute } from '@tanstack/react-router'
import { useState } from 'react'
import { ErrorState, PageHeader } from '@/components/states/states'
import { Badge, Panel, PanelHeader, Skeleton } from '@/components/ui/primitives'
import { requireLab } from '@/lib/access'
import { cn } from '@/lib/cn'
import { policyQuery, rulebaseQuery } from '@/lib/domain'

export const Route = createFileRoute('/_app/knowledge')({
  beforeLoad: requireLab,
  component: KnowledgePage,
})

interface RuleBaseChoice {
  name: string
  label: string
  policy: string
}

const RULEBASES: [RuleBaseChoice, ...RuleBaseChoice[]] = [
  { name: 'risk', label: 'Risk diagnosis (forward chaining)', policy: 'risk_limits' },
  { name: 'profile', label: 'Investor profiling (backward chaining)', policy: 'profile' },
]

function KnowledgePage() {
  const [active, setActive] = useState<RuleBaseChoice>(RULEBASES[0])
  const rb = useQuery(rulebaseQuery(active.name))
  const policy = useQuery(policyQuery(active.policy))
  return (
    <>
      <PageHeader title="Knowledge Base" description="Versioned production rules and the policy thresholds they use." />
      <fieldset className="mb-4 flex flex-wrap gap-1.5 min-w-0">
<legend className="sr-only">Rule base</legend>
        {RULEBASES.map((r) => (
          <button
            key={r.name}
            type="button"
            aria-pressed={r.name === active.name}
            onClick={() => setActive(r)}
            className={cn(
              'h-8 rounded-full border px-3 text-dense',
              r.name === active.name ? 'border-accent bg-accent-weak text-accent' : 'border-line bg-surface text-fg-muted',
            )}
          >
            {r.label}
          </button>
        ))}
      </fieldset>
      <div className="grid gap-4 xl:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
        <Panel>
          <PanelHeader title="Rules" description={rb.data ? rb.data.ref : undefined} />
          {rb.isError ? (
            <ErrorState error={rb.error} title="Couldn't load the rule base" className="m-4" />
          ) : rb.isPending ? (
            <Skeleton className="m-5 h-64" />
          ) : (
            <ul className="divide-y divide-line">
              {rb.data.rules.map((r) => (
                <li key={r.id} className="space-y-1.5 px-5 py-3">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-dense font-medium text-fg">{r.id}</span>
                    <Badge tone={r.type === 'meta' ? 'replay' : 'neutral'}>{r.type}</Badge>
                    <Badge>{r.category}</Badge>
                    <Badge>salience {r.salience}</Badge>
                    {r.severity !== 'info' ? <Badge tone="warning">{r.severity}</Badge> : null}
                  </div>
                  <p className="text-dense text-fg">{r.description}</p>
                  <pre className="overflow-x-auto rounded-[var(--radius-control)] bg-surface-2 p-2.5 font-mono text-caption text-fg-muted">
                    {`IF   ${r.conditions.join('\n AND ')}\nTHEN ${r.action}`}
                  </pre>
                  {r.rationale ? <p className="text-caption text-fg-subtle">{r.rationale}</p> : null}
                </li>
              ))}
            </ul>
          )}
        </Panel>
        <Panel>
          <PanelHeader title="Policy" description={policy.data ? String(policy.data.ref) : undefined} />
          {policy.isError ? (
            <ErrorState error={policy.error} title="Couldn't load the policy" className="m-4" />
          ) : policy.isPending ? (
            <Skeleton className="m-5 h-64" />
          ) : (
            <pre className="max-h-[75vh] overflow-auto p-5 font-mono text-caption text-fg-muted">
              {JSON.stringify(policy.data.data, null, 2)}
            </pre>
          )}
        </Panel>
      </div>
    </>
  )
}
