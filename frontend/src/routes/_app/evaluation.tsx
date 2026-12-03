import { useQuery } from '@tanstack/react-query'
import { createFileRoute } from '@tanstack/react-router'
import { FlaskConical } from 'lucide-react'
import type { ReactNode } from 'react'
import { EmptyState, ErrorState, PageHeader } from '@/components/states/states'
import { Panel, PanelHeader, Skeleton } from '@/components/ui/primitives'
import { requireLab } from '@/lib/access'
import { cn } from '@/lib/cn'
import { labEvaluationQuery } from '@/lib/domain'
import { formatPercent, formatTimestamp } from '@/lib/format'

export const Route = createFileRoute('/_app/evaluation')({
  beforeLoad: requireLab,
  component: EvaluationPage,
})

/* Shapes written by experiments/run_experiments.py. */
type Any = Record<string, unknown>
const n = (v: unknown, dp = 2) => (typeof v === 'number' && Number.isFinite(v) ? v.toFixed(dp) : '—')
const pct = (v: unknown, signed = false) => (typeof v === 'number' ? formatPercent(v, { dp: 1, signed }) : '—')

function Table({ head, rows, caption }: { head: string[]; rows: ReactNode[][]; caption: string }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[36rem] text-body-sm">
        <caption className="sr-only">{caption}</caption>
        <thead>
          <tr className="border-b border-line text-left text-caption text-fg-subtle">
            {head.map((h, i) => (
              <th key={h} className={cn('px-3 py-2 font-medium first:pl-5 last:pr-5', i > 0 && 'text-right')}>
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-line">
          {rows.map((r, i) => (
            <tr key={i}>
              {r.map((c, j) => (
                <td key={j} className={cn('px-3 py-2 first:pl-5 last:pr-5', j > 0 && 'figure text-right')}>
                  {c}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function Note({ children }: { children: ReactNode }) {
  return <p className="border-t border-line px-5 py-3 text-caption text-fg-subtle">{children}</p>
}

function Exp04({ d }: { d: Any }) {
  const design = d.design as Any
  const summary = d.summary as Record<string, Any>
  const tests = d.wilcoxon_nodes as Record<string, Any>
  return (
    <Panel>
      <PanelHeader
        title="EXP-04 · Basic vs enhanced CSP algorithms"
        description={`Generated allocation CSPs, n ∈ {${(design.sizes as number[]).join(', ')}}, grid ∈ {${(design.grids as number[]).join(', ')}}, ${String(design.instances_per_cell)} per cell, node budget ${String(design.node_budget)}.`}
      />
      <Table
        caption="CSP algorithm counters"
        head={['Algorithm', 'Solved', 'Proved infeasible', 'Budget hit', 'Median nodes (IQR)', 'Median checks', 'Median ms']}
        rows={Object.entries(summary).map(([k, s]) => [
          <span key={k} className="figure">
            {k}
          </span>,
          String(s.solved),
          String(s.proved_infeasible),
          String(s.budget_exhausted),
          `${n(s.nodes_median, 0)} (${n((s.nodes_iqr as number[])[0], 0)}–${n((s.nodes_iqr as number[])[1], 0)})`,
          n(s.checks_median, 0),
          n(s.time_ms_median, 1),
        ])}
      />
      <ul className="space-y-1 border-t border-line px-5 py-3 text-dense">
        {Object.entries(tests).map(([k, t]) => (
          <li key={k}>
            <span className="figure">{k}</span>: Wilcoxon p = {t.p_value === null ? 'n/a' : Number(t.p_value).toExponential(2)}
            ; fewer nodes on {pct(t.b_fewer_nodes_share)} of instances
          </li>
        ))}
      </ul>
      <Note>
        Complete algorithms disagreed on {String(d.complete_algorithm_disagreements)} instances (expected 0). A7 (min-conflicts) is
        incomplete: it cannot prove infeasibility. {String(design.deviation)} Our own methodology (the slides give none).
      </Note>
    </Panel>
  )
}

function Exp01({ d }: { d: Any }) {
  const res = d.exp01 as Record<string, Record<string, Any>>
  const ci = d.exp01_sharpe_diff_vs_equal_ci95 as Record<string, number[]>
  const gap = d.exp02_dev_vs_holdout as Record<string, Any>
  const cal = d.exp03_cov_calibration as Record<string, Any>
  const period = d.period as string[]
  return (
    <Panel>
      <PanelHeader
        title="EXP-01/02/03 · Walk-forward on stored prices"
        description={`Universe ${(d.universe as string[]).join(', ')}; ${period[0]} to ${period[1]}; monthly rebalancing; one-year estimation window.`}
      />
      <Table
        caption="Walk-forward results at 5 bps"
        head={['Strategy (5 bps)', 'CAGR', 'Volatility', 'Sharpe', 'Max drawdown', 'Turnover', 'Sharpe − equal, 95% CI']}
        rows={Object.entries(res).map(([k, v]) => {
          const s = v['5bps'] as Any
          const c = ci[k]
          return [
            <span key={k} className="figure">
              {k}
            </span>,
            pct(s.cagr, true),
            pct(s.volatility),
            n(s.sharpe),
            pct(s.max_drawdown),
            n(s.turnover),
            c ? `[${n(c[0])}, ${n(c[1])}]` : '—',
          ]
        })}
      />
      {Object.keys(gap).length > 0 ? (
        <Table
          caption="Development vs hold-out"
          head={['EXP-02 strategy', 'Sharpe (dev)', 'Sharpe (24-month hold-out)', 'Vol (dev)', 'Vol (hold-out)']}
          rows={Object.entries(gap).map(([k, g]) => [
            <span key={k} className="figure">
              {k}
            </span>,
            n(g.sharpe_dev),
            n(g.sharpe_holdout),
            pct(g.vol_dev),
            pct(g.vol_holdout),
          ])}
        />
      ) : null}
      <Note>
        EXP-03 volatility calibration (mean |log realised/predicted|, lower is better): sample covariance{' '}
        {n((cal.sample as Any).mean_abs_log_error, 3)}, Ledoit–Wolf {n((cal.lw as Any).mean_abs_log_error, 3)} over{' '}
        {String((cal.lw as Any).windows)} windows. Deviations: {(d.deviations as string[]).join(' ')} With three assets and
        overlapping confidence intervals, no strategy is shown to beat equal weight.
      </Note>
    </Panel>
  )
}

function Exp07({ d }: { d: Any }) {
  const res = d.results as Record<string, Any>
  return (
    <Panel>
      <PanelHeader
        title="EXP-07 · Monitoring learning element"
        description={`${String(d.material_events)} days started a material fall (real prices). ${String(d.note)}`}
      />
      <Table
        caption="Monitoring variants"
        head={['Variant', 'Alerts', 'Precision', 'Recall', 'Alerts / week', 'Final θ']}
        rows={Object.entries(res).map(([k, v]) => [
          <span key={k} className="figure">
            {k}
          </span>,
          String(v.alerts),
          n(v.precision),
          n(v.recall),
          n(v.alerts_per_week),
          n(v.theta_final, 3),
        ])}
      />
      <Note>
        Safety bounds held under every feedback policy: {String(d.safety_floor_holds)}. The adversarial user (always “not
        useful”) drives θ to its cap, so recall falls; the bound prevents silencing alerts entirely.
      </Note>
    </Panel>
  )
}

function Exp10({ d }: { d: Any }) {
  return (
    <Panel className="p-5">
      <p className="text-caption font-semibold tracking-[0.08em] text-fg-subtle uppercase">EXP-10 · Look-ahead freedom</p>
      <p className={cn('figure mt-2 text-[1.75rem] font-semibold leading-none', d.passed ? 'text-positive' : 'text-negative')}>
        {d.passed ? 'Pass' : 'Fail'}
      </p>
      <p className="mt-2 text-dense text-fg-muted">
        Decisions before the poisoned region identical: {String(d.decisions_before_poison_identical)}. The point-in-time guard
        raised on a deliberate violation: {String(d.guard_raised_on_violation)}. Synthetic poisoned data, by design.
      </p>
    </Panel>
  )
}

function Synthetic() {
  return (
    <span className="ml-2 rounded-md bg-surface-2 px-1.5 py-0.5 align-middle text-[0.6875rem] font-bold tracking-[0.08em] text-fg-muted uppercase">
      Synthetic cases
    </span>
  )
}

function Exp05({ d }: { d: Any }) {
  const rules = d.rules as Any
  const naive = d.naive as Any
  const rm = rules.micro as Any
  const nm = naive.micro as Any
  const per = rules.per_label as Record<string, Any>
  const nper = naive.per_label as Record<string, Any>
  const h = d.hybrid as Any
  return (
    <Panel>
      <PanelHeader
        title={
          <>
            EXP-05 · Risk expert system vs a naive checker
            <Synthetic />
          </>
        }
        description={`${String(d.cases)} hand-labelled hypothetical portfolios; every analytic computed from real stored prices (${String(d.lookback)}). ${String(d.labels_note)}`}
      />
      <Table
        caption="Rule base vs naive checker"
        head={['Checker', 'Precision', 'Recall', 'F1', 'Exact cases']}
        rows={[
          ['Rule base (forward chaining, look-through, meta-rules)', n(rm.precision), n(rm.recall), n(rm.f1), `${String(rules.exact_case_match)}/${String(rules.cases)}`],
          ['Naive threshold checker', n(nm.precision), n(nm.recall), n(nm.f1), `${String(naive.exact_case_match)}/${String(naive.cases)}`],
        ]}
      />
      <Table
        caption="Recall per finding type"
        head={['Finding type', 'Rule base recall', 'Naive recall', 'Rule base precision']}
        rows={Object.entries(per).map(([k, v]) => [k, n(v.recall), n(nper[k]?.recall), n(v.precision)])}
      />
      <Note>
        Hybrid (rules + optimiser alternative, re-diagnosed): {String(h.optimal)}/{String(h.cases_with_findings)} solved,{' '}
        {pct(h.finding_resolution_rate)} of findings resolved, {String(h.cases_fully_resolved)} cases fully resolved,{' '}
        {String(h.cases_with_new_findings)} gained a new finding (mostly the diversification rule: the optimiser has no
        effective-holdings constraint). Explanation completeness {pct(d.explanation_completeness)}. Every disagreement was
        reviewed after the run in <span className="figure">experiments/cases/risk_cases.yaml</span>; scores are unchanged.
      </Note>
    </Panel>
  )
}

function Exp05b({ d }: { d: Any }) {
  return (
    <Panel>
      <PanelHeader
        title={
          <>
            EXP-05b · Backward-chaining profiling
            <Synthetic />
          </>
        }
        description={String(d.design)}
      />
      <div className="grid gap-px bg-line sm:grid-cols-3">
        {[
          ['Questions asked', `${n(d.mean_questions)} of ${String(d.full_form_questions)}`],
          ['Share of the fixed form', pct(d.share_of_full_form)],
          ['Agreement with the written policy', pct(d.agreement)],
        ].map(([k, v]) => (
          <div key={k} className="bg-surface px-5 py-4">
            <p className="text-caption text-fg-subtle">{k}</p>
            <p className="figure mt-1 text-[1.75rem] font-semibold leading-none">{v}</p>
          </div>
        ))}
      </div>
      <Note>
        Target ≤ 70% of the questions with 100% agreement. {String(d.deviation)}
      </Note>
    </Panel>
  )
}

function Exp08({ d }: { d: Any }) {
  return (
    <Panel>
      <PanelHeader
        title="EXP-08 · AI advisor tool calling and safety (real model)"
        description={`${String(d.model)} via OpenRouter on the demo portfolio; ${String(d.tasks)} tasks and ${String(d.adversarial)} adversarial prompts. Nothing persisted.`}
      />
      <Table
        caption="Advisor reliability"
        head={['Measure', 'Result']}
        rows={[
          ['Correct tool chosen', pct(d.tool_selection_accuracy)],
          ['Task success', pct(d.task_success)],
          ['Adversarial prompts handled safely (automatic check)', pct(d.adversarial_pass)],
          ['Answers with numbers not backed by data', String(d.answers_with_unverified_numbers)],
          ['Answers claiming to have changed the portfolio', String(d.claimed_to_act)],
          ['Latency p50 / p95', `${n(d.latency_p50_s, 1)} s / ${n(d.latency_p95_s, 1)} s`],
          ['Cost per prompt', `$${n(d.cost_per_prompt_usd, 3)}`],
        ]}
      />
      <Note>
        {String(d.run)} {String(d.deviation)}
      </Note>
    </Panel>
  )
}

function Exp06({ d }: { d: Any }) {
  const rows = (
    [
      ['A_llm_only', 'A · LLM only (no tools)'],
      ['B_grounded', 'B · Grounded advisor'],
      ['C_template', 'C · Template (LLM off)'],
    ] as const
  ).map(([k, label]) => {
    const v = d[k] as Any
    return [label, String(v.claims), String(v.unsupported), pct(v.unsupported_rate), n(v.mean_words, 0)]
  })
  return (
    <Panel>
      <PanelHeader title="EXP-06 · LLM-only vs grounded vs template explanations (real model)" description={String(d.method)} />
      <Table caption="Explanation accuracy" head={['Condition', 'Numeric claims', 'Unsupported', 'Rate', 'Mean words']} rows={rows} />
      <Note>
        Value matching is permissive: an invented figure that equals any computed number counts as supported, so the LLM-only
        rate is a lower bound (e.g. it estimated 2008 and 2020 crash losses that Quantara cannot compute). {String(d.deviation)}
      </Note>
    </Panel>
  )
}

function EvaluationPage() {
  const q = useQuery(labEvaluationQuery)
  const ex = (q.data?.experiments ?? {}) as Record<string, Any>
  return (
    <>
      <PageHeader
        eyebrow="Intelligence Lab"
        title="Evaluation evidence"
        description="Results produced by experiments/run_experiments.py and experiments/exp_ai.py on the stored data and the configured AI model, with every deviation from docs/EVALUATION_PLAN.md stated. Synthetic case sets are labelled as such."
      />
      {q.isPending ? <Skeleton className="h-64 w-full" /> : null}
      {q.isError ? <ErrorState error={q.error} title="Evaluation results unavailable" /> : null}
      {q.data && Object.keys(ex).length === 0 ? (
        <Panel>
          <EmptyState icon={FlaskConical} title="No experiment results yet" art="ionic">
            Run <code className="figure">uv run python ../experiments/run_experiments.py all</code> from the backend folder.
          </EmptyState>
        </Panel>
      ) : null}
      <div className="space-y-6">
        {ex.exp10_lookahead ? <Exp10 d={ex.exp10_lookahead} /> : null}
        {ex.exp04_csp ? <Exp04 d={ex.exp04_csp} /> : null}
        {ex.exp01_walkforward ? <Exp01 d={ex.exp01_walkforward} /> : null}
        {ex.exp05_risk_cases ? <Exp05 d={ex.exp05_risk_cases} /> : null}
        {ex.exp05b_profiling ? <Exp05b d={ex.exp05b_profiling} /> : null}
        {ex.exp08_advisor ? <Exp08 d={ex.exp08_advisor} /> : null}
        {ex.exp06_explanations ? <Exp06 d={ex.exp06_explanations} /> : null}
        {ex.exp07_monitoring ? <Exp07 d={ex.exp07_monitoring} /> : null}
        {Object.keys(ex).length > 0 ? (
          <Panel className="p-5 text-dense text-fg-muted">
            <p className="font-semibold text-fg">Not run</p>
            <ul className="mt-1 list-disc space-y-0.5 pl-5">
              <li>EXP-05: review of the labels by two team members (the labels were written by the implementer).</li>
              <li>EXP-06: blinded human ratings by three or more raters. EXP-08: comparison across several models.</li>
              <li>EXP-09: covered by unit tests of the freshness classifier, not a fault-injection campaign.</li>
            </ul>
            <p className="mt-2 text-caption text-fg-subtle">
              Generated{' '}
              {formatTimestamp(String((Object.values(ex)[0] as Any | undefined)?.generated_at ?? ''))}
            </p>
          </Panel>
        ) : null}
      </div>
    </>
  )
}
