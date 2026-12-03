import { createFileRoute } from '@tanstack/react-router'
import { useState } from 'react'
import { ErrorState, PageHeader } from '@/components/states/states'
import { Button } from '@/components/ui/button'
import { Badge, Panel, PanelHeader } from '@/components/ui/primitives'
import { requireLab } from '@/lib/access'
import { cn } from '@/lib/cn'
import { useCspRun, type CspRunIn, type CspRunOut } from '@/lib/domain'

export const Route = createFileRoute('/_app/csp')({
  beforeLoad: requireLab,
  component: CspPage,
})

type Problem = CspRunIn['problem']

const PROBLEMS: Array<{ value: Problem; label: string; source: string }> = [
  { value: 'four_houses', label: '4-houses puzzle', source: 'CSP deck p58-64' },
  { value: 'australia', label: 'Map colouring (Australia)', source: 'CSP deck p17, p55-57, p78-84' },
  { value: 'queens', label: 'N-queens', source: 'CSP deck p66-77' },
  { value: 'allocation', label: 'Portfolio allocation', source: 'docs/INTELLIGENCE_DESIGN.md §5' },
]

const ALGOS = ['A0', 'A1', 'A2', 'A3', 'A4', 'A5', 'A6', 'A7', 'A8'] as const

const DEFAULT_ALLOCATION = JSON.stringify(
  {
    assets: ['SPY', 'QQQ', 'TLT', 'GLD', 'IBIT'],
    grid: 0.05,
    upper: { IBIT: 0.05 },
    groups: [{ id: 'equity', label: 'Stocks', members: ['SPY', 'QQQ'], hi: 0.6 }],
    min_position: 0.1,
    min_holdings: 3,
    max_holdings: 4,
  },
  null,
  2,
)

const OUTCOME_TONE: Record<string, 'positive' | 'negative' | 'warning' | 'info' | 'neutral'> = {
  solution: 'positive',
  consistent: 'neutral',
  violation: 'negative',
  wipeout: 'warning',
  bound: 'info',
}

type Result = CspRunOut['results'][number]

function SearchTree({ result }: { result: Result }) {
  if (result.tree.length === 0) return <p className="text-dense text-fg-muted">No tree recorded for this algorithm.</p>
  return (
    // tabIndex: the scrollable tree must be reachable by keyboard (WCAG 2.1.1).
    <ol
      tabIndex={0}
      className="max-h-[28rem] space-y-0.5 overflow-auto rounded-sm font-mono text-caption"
      aria-label={`${result.algorithm} search tree`}
    >
      {result.tree.map((n) => {
        const node = n as {
          id: number
          depth: number
          var: string
          value: string | number
          outcome: string
          reason: string
          failed: string | null
          pruned: Array<[string, Array<string | number>]>
        }
        return (
          <li key={node.id} style={{ paddingLeft: `${(node.depth - 1) * 14}px` }} className="flex flex-wrap items-center gap-2">
            <span className="text-fg">
              {node.var} = {String(node.value)}
            </span>
            <Badge tone={OUTCOME_TONE[node.outcome] ?? 'neutral'}>{node.outcome}</Badge>
            <span className="text-fg-subtle">{node.reason}</span>
            {node.failed ? <span className="text-negative">{node.failed}</span> : null}
            {node.pruned.length ? (
              <span className="text-fg-muted">
                pruned {node.pruned.map(([v, vals]) => `${v}:{${vals.join(',')}}`).join(' ')}
              </span>
            ) : null}
          </li>
        )
      })}
    </ol>
  )
}

function CspPage() {
  const run = useCspRun()
  const [problem, setProblem] = useState<Problem>('four_houses')
  const [n, setN] = useState(4)
  const [algorithms, setAlgorithms] = useState<string[]>(['A1', 'A4', 'A5', 'A6'])
  const [allocation, setAllocation] = useState(DEFAULT_ALLOCATION)
  const [parseError, setParseError] = useState<string | null>(null)
  const [selected, setSelected] = useState<string | null>(null)

  const submit = () => {
    let alloc: CspRunIn['allocation'] = null
    if (problem === 'allocation') {
      try {
        alloc = JSON.parse(allocation) as CspRunIn['allocation']
      } catch {
        setParseError('The allocation is not valid JSON.')
        return
      }
    }
    setParseError(null)
    run.mutate(
      { problem, n, algorithms, max_nodes: 50000, trace_limit: 500, seed: 0, allocation: alloc },
      { onSuccess: (r) => setSelected(r.results[0]?.algorithm ?? null) },
    )
  }

  const out = run.data
  const shown = out?.results.find((r) => r.algorithm === selected) ?? out?.results[0]
  return (
    <>
      <PageHeader
        title="CSP Explorer"
        description="Run the lecture problems or a portfolio allocation with different search algorithms and compare their work."
      />
      <div className="space-y-4">
        <Panel>
          <PanelHeader title="Problem and algorithms" />
          <div className="grid gap-5 p-5 lg:grid-cols-2">
            <fieldset className="min-w-0 space-y-2">
              <legend className="text-dense font-medium text-fg">Problem</legend>
              {PROBLEMS.map((p) => (
                <label key={p.value} className="flex items-start gap-2 text-dense">
                  <input
                    type="radio"
                    name="problem"
                    aria-label={`${p.label} (${p.source})`}
                    checked={problem === p.value}
                    onChange={() => setProblem(p.value)}
                  />
                  {p.label} <span className="text-fg-subtle">({p.source})</span>
                </label>
              ))}
              {problem === 'queens' ? (
                <label className="block text-dense">
                  <span className="text-fg-muted">Board size</span>
                  <input
                    type="number"
                    min={1}
                    max={12}
                    value={n}
                    onChange={(e) => setN(Math.max(1, Math.min(12, Number(e.target.value) || 4)))}
                    className="mt-1 h-9 w-24 rounded-[var(--radius-control)] border border-line bg-surface px-2 text-fg"
                  />
                </label>
              ) : null}
              {problem === 'allocation' ? (
                <label className="block text-dense">
                  <span className="text-fg-muted">Constraints (JSON)</span>
                  <textarea
                    value={allocation}
                    onChange={(e) => setAllocation(e.target.value)}
                    rows={12}
                    className="mt-1 w-full rounded-[var(--radius-control)] border border-line bg-surface p-2 font-mono text-caption text-fg"
                  />
                </label>
              ) : null}
            </fieldset>
            <fieldset className="min-w-0 space-y-2">
              <legend className="text-dense font-medium text-fg">Algorithms</legend>
              <div className="grid grid-cols-3 gap-2 sm:grid-cols-5">
                {ALGOS.map((a) => (
                  <label key={a} className="inline-flex items-center gap-1.5 text-dense text-fg">
                    <input
                      type="checkbox"
                      checked={algorithms.includes(a)}
                      onChange={() => setAlgorithms((xs) => (xs.includes(a) ? xs.filter((x) => x !== a) : [...xs, a]))}
                    />
                    {a}
                  </label>
                ))}
              </div>
              <p className="text-caption text-fg-subtle">
                A0 generate-and-test · A1 backtracking · A2 +MRV · A3 +MRV+LCV · A4 forward checking · A5 FC+MRV+LCV · A6
                arc consistency · A7 min-conflicts · A8 branch and bound. Budget: 50,000 nodes or 5 s per algorithm.
              </p>
              <Button variant="primary" disabled={run.isPending || algorithms.length === 0} onClick={submit}>
                {run.isPending ? 'Running…' : 'Run'}
              </Button>
            </fieldset>
          </div>
        </Panel>

        {parseError ? <p className="text-dense text-negative">{parseError}</p> : null}
        {run.isError ? <ErrorState error={run.error} title="Couldn't run the search" /> : null}

        {out ? (
          <>
            <Panel>
              <PanelHeader title="Counters" description="Budget exhaustion is never reported as 'no solution'." />
              <div className="overflow-x-auto">
                <table className="w-full text-left text-dense" aria-label="Algorithm counters">
                  <thead className="border-b border-line text-fg-muted">
                    <tr>
                      {['Algorithm', 'Status', 'Nodes', 'Checks', 'Backtracks', 'Pruned', 'Max depth', 'Time (ms)', 'Solution'].map((h) => (
                        <th key={h} className="px-4 py-2 font-medium">
                          {h}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-line font-mono">
                    {out.results.map((r) => (
                      <tr
                        key={r.algorithm}
                        className={cn('cursor-pointer hover:bg-surface-2/60', shown?.algorithm === r.algorithm && 'bg-surface-2')}
                        onClick={() => setSelected(r.algorithm)}
                      >
                        <td className="px-4 py-2">
                          <button type="button" className="text-left text-accent underline" onClick={() => setSelected(r.algorithm)}>
                            {r.algorithm}
                          </button>
                        </td>
                        <td className="px-4 py-2">{r.status}</td>
                        <td className="px-4 py-2">{r.counters.nodes}</td>
                        <td className="px-4 py-2">{r.counters.checks}</td>
                        <td className="px-4 py-2">{r.counters.backtracks}</td>
                        <td className="px-4 py-2">{r.counters.pruned}</td>
                        <td className="px-4 py-2">{r.counters.max_depth}</td>
                        <td className="px-4 py-2">{r.counters.time_ms}</td>
                        <td className="px-4 py-2 font-sans">
                          {r.solution
                            ? Object.entries(r.solution)
                                .map(([k, v]) => `${k}=${v}`)
                                .join(', ')
                            : '—'}
                          {r.optimal != null ? ` (cost ${r.cost?.toFixed(3)}, ${r.optimal ? 'proven optimal' : 'best found'})` : ''}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Panel>

            {out.allocation ? (
              <Panel>
                <PanelHeader title={`Allocation verdict: ${String(out.allocation.status)}`} />
                <div className="space-y-2 p-5 text-dense">
                  <p className="text-fg">{String(out.allocation.message)}</p>
                  {Array.isArray(out.allocation.conflict) && out.allocation.conflict.length ? (
                    <p className="text-fg-muted">
                      Minimal conflict (QuickXplain):{' '}
                      {(out.allocation.conflict as Array<{ label: string }>).map((c) => c.label).join('; ')}
                    </p>
                  ) : null}
                  {Array.isArray(out.allocation.relaxations)
                    ? (out.allocation.relaxations as Array<{ text: string; sufficient: boolean }>).map((r) => (
                        <p key={r.text} className="text-fg">
                          {r.text} {r.sufficient ? '' : '(not sufficient alone)'}
                        </p>
                      ))
                    : null}
                </div>
              </Panel>
            ) : null}

            <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(0,2fr)]">
              <Panel>
                <PanelHeader title="Model ⟨X, D, C⟩" />
                <div className="space-y-3 p-5 text-caption">
                  <div>
                    <p className="font-medium text-fg">Domains</p>
                    <ul className="font-mono text-fg-muted">
                      {out.variables.map((v) => (
                        <li key={v}>
                          {v}: {'{'}
                          {(out.domains[v] ?? []).join(', ')}
                          {'}'}
                        </li>
                      ))}
                    </ul>
                  </div>
                  <div>
                    <p className="font-medium text-fg">Constraints ({out.constraints.length})</p>
                    <ul tabIndex={0} aria-label="Constraints" className="max-h-60 overflow-auto rounded-sm font-mono text-fg-muted">
                      {out.constraints.map((c, i) => (
                        <li key={`${c}-${i}`}>{c}</li>
                      ))}
                    </ul>
                  </div>
                  {shown?.preprocessing.length ? (
                    <p className="text-fg-muted">
                      Node consistency removed:{' '}
                      {shown.preprocessing
                        .map((p) => `${String(p.var)} ∖ {${(p.removed as Array<string | number>).join(',')}}`)
                        .join('; ')}
                    </p>
                  ) : null}
                </div>
              </Panel>
              <Panel>
                <PanelHeader
                  title={`Search tree: ${shown?.algorithm ?? ''}`}
                  description={shown?.tree_truncated ? 'Showing the first 500 nodes.' : shown?.label}
                />
                <div className="p-5">{shown ? <SearchTree result={shown} /> : null}</div>
              </Panel>
            </div>
          </>
        ) : null}
      </div>
    </>
  )
}
