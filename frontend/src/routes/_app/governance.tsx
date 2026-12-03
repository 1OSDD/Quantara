import { useQuery } from '@tanstack/react-query'
import { createFileRoute } from '@tanstack/react-router'
import { ChevronRight, CircleX, FileClock, Lock, RefreshCw, ScrollText, ShieldCheck } from 'lucide-react'
import { Fragment, useState } from 'react'
import { EmptyState, ErrorState, PageHeader } from '@/components/states/states'
import { Button } from '@/components/ui/button'
import { Badge, Field, Panel, PanelHeader, Skeleton, Tooltip } from '@/components/ui/primitives'
import { requireLab } from '@/lib/access'
import { cn } from '@/lib/cn'
import { formatTimestamp, shortHash } from '@/lib/format'
import { auditQuery, chainVerifyQuery, decisionRecordsQuery, hasAnyRole } from '@/lib/queries'

export const Route = createFileRoute('/_app/governance')({
  beforeLoad: requireLab,
  component: GovernancePage,
})

function GovernancePage() {
  const { session } = Route.useRouteContext()
  const canAudit = hasAnyRole(session, ['auditor', 'admin'])
  return (
    <>
      <PageHeader
        title="Governance Center"
        description="Tamper-evident decision records, the audit trail and (from P5) the policies that govern every recommendation."
      />
      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_380px]">
        <div className="min-w-0 space-y-4">
          <DecisionRecords />
          {canAudit ? (
            <AuditLog />
          ) : (
            <Panel>
              <EmptyState icon={Lock} title="Audit log requires the auditor role">
                Investors see their own decision records. The full audit trail is visible to auditors and administrators.
              </EmptyState>
            </Panel>
          )}
        </div>
        <div className="space-y-4">
          <ChainPanel />
          <Panel aria-labelledby="pol-h">
            <PanelHeader id="pol-h" title="Policies and approvals" description="Arrives in P5" />
            <p className="px-5 py-4 text-dense text-fg-muted">
              Versioned policy thresholds (labelled “Quantara policy assumption”), the proposal approval queue and
              data-quality gates will be listed here. No policy is active in this build.
            </p>
          </Panel>
        </div>
      </div>
    </>
  )
}

function ChainPanel() {
  const q = useQuery(chainVerifyQuery)
  const d = q.data
  return (
    <Panel aria-labelledby="chain-h" aria-busy={q.isFetching}>
      <PanelHeader
        id="chain-h"
        title="Chain integrity"
        description="Recomputes every record hash from its content"
        actions={
          <Button size="sm" onClick={() => void q.refetch()} disabled={q.isFetching}>
            <RefreshCw aria-hidden className={cn(q.isFetching && 'animate-spin')} />
            Verify
          </Button>
        }
      />
      <div className="px-5 py-4">
        {q.isError ? (
          <ErrorState error={q.error} title="Verification could not run" />
        ) : !d ? (
          <Skeleton className="h-40" />
        ) : (
          <>
            <output
              className={cn(
                'flex items-center gap-3 rounded-[var(--radius-control)] border px-3 py-3',
                d.ok ? 'border-line bg-surface-2' : 'border-negative/40 bg-surface',
              )}
            >
              {d.ok ? (
                <ShieldCheck aria-hidden className="size-6 text-positive" />
              ) : (
                <CircleX aria-hidden className="size-6 text-negative" />
              )}
              <div>
                <p className="text-body-sm font-semibold text-fg">
                  {d.ok ? 'Chain intact' : `Chain broken at record #${d.first_broken_seq}`}
                </p>
                <p className="text-caption text-fg-muted">{d.ok ? 'Every link verified' : d.reason}</p>
              </div>
            </output>
            <dl className="mt-3 divide-y divide-line">
              <Field label="Records checked" mono>
                {d.records_checked}
              </Field>
              <Field label="Head record" mono>
                {d.head_seq ? `#${d.head_seq}` : '—'}
              </Field>
              <Field label="Head hash" mono>
                <Tooltip content={<span className="font-mono break-all">{d.head_hash}</span>}>
                  <span tabIndex={0}>{shortHash(d.head_hash, 16)}</span>
                </Tooltip>
              </Field>
              <Field label="Verified at" mono>
                {formatTimestamp(d.verified_at)}
              </Field>
            </dl>
            <p className="mt-3 text-caption text-fg-muted">
              <span className="font-medium text-fg">Limitation. </span>
              {d.limitation}
            </p>
          </>
        )}
      </div>
    </Panel>
  )
}

function DecisionRecords() {
  const q = useQuery(decisionRecordsQuery(50))
  const [open, setOpen] = useState<string | null>(null)
  return (
    <Panel aria-labelledby="rec-h" className="overflow-hidden">
      <PanelHeader
        id="rec-h"
        title="Decision records"
        description={q.data ? `${q.data.total} record${q.data.total === 1 ? '' : 's'} visible to you · newest first` : 'Append-only, hash-chained'}
      />
      {q.isError ? (
        <div className="p-4">
          <ErrorState error={q.error} title="Records unavailable" onRetry={() => void q.refetch()} />
        </div>
      ) : !q.data ? (
        <div className="space-y-2 p-5">
          {[0, 1, 2].map((i) => (
            <Skeleton key={i} className="h-9" />
          ))}
        </div>
      ) : q.data.items.length === 0 ? (
        <EmptyState icon={FileClock} title="No decision records yet">
          Records appear when profiles, proposals and approvals are made (P2 onwards).
        </EmptyState>
      ) : (
        <section className="overflow-x-auto" tabIndex={0} aria-label="Decision records table">
          <table className="w-full text-dense">
            <caption className="sr-only">Decision records</caption>
            <thead className="bg-surface-2 text-left text-caption text-fg-muted">
              <tr>
                <th scope="col" className="w-8 px-3 py-2">
                  <span className="sr-only">Details</span>
                </th>
                <th scope="col" className="px-3 py-2 font-medium">Seq</th>
                <th scope="col" className="px-3 py-2 font-medium">Type</th>
                <th scope="col" className="px-3 py-2 font-medium">Time</th>
                <th scope="col" className="px-3 py-2 font-medium">User</th>
                <th scope="col" className="px-3 py-2 font-medium">Hash</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {q.data.items.map((r) => {
                const expanded = open === r.id
                return (
                  <Fragment key={r.id}>
                    <tr className="hover:bg-surface-2/60">
                      <td className="px-3 py-2">
                        <button
                          type="button"
                          className="flex size-6 items-center justify-center rounded text-fg-muted hover:bg-surface-2"
                          onClick={() => setOpen(expanded ? null : r.id)}
                          aria-expanded={expanded}
                          aria-label={`${expanded ? 'Hide' : 'Show'} record ${r.seq} payload`}
                        >
                          <ChevronRight aria-hidden className={cn('size-4 transition-transform', expanded && 'rotate-90')} />
                        </button>
                      </td>
                      <td className="px-3 py-2 font-mono tabular text-fg">#{r.seq}</td>
                      <td className="px-3 py-2">
                        <Badge tone={r.type === 'chain_genesis' ? 'accent' : 'neutral'}>{r.type}</Badge>
                      </td>
                      <td className="px-3 py-2 font-mono tabular whitespace-nowrap text-fg-muted">{formatTimestamp(r.ts)}</td>
                      <td className="px-3 py-2 font-mono text-fg-muted">{r.user_pseudonym ?? 'system'}</td>
                      <td className="px-3 py-2 font-mono text-fg-muted">{shortHash(r.hash, 12)}</td>
                    </tr>
                    {expanded ? (
                      <tr className="bg-surface-2/50">
                        <td>
                          <span className="sr-only">Payload</span>
                        </td>
                        <td colSpan={5} className="px-3 py-3">
                          <dl className="grid gap-1 font-mono text-caption text-fg-muted sm:grid-cols-[auto_1fr] sm:gap-x-4">
                            <dt>hash</dt>
                            <dd className="break-all text-fg">{r.hash}</dd>
                            <dt>prev_hash</dt>
                            <dd className="break-all">{r.prev_hash}</dd>
                          </dl>
                          <pre tabIndex={0} className="mt-2 max-h-64 overflow-auto rounded-md border border-line bg-surface p-3 font-mono text-caption text-fg">
                            {JSON.stringify(r.payload, null, 2)}
                          </pre>
                        </td>
                      </tr>
                    ) : null}
                  </Fragment>
                )
              })}
            </tbody>
          </table>
        </section>
      )}
    </Panel>
  )
}

function AuditLog() {
  const q = useQuery(auditQuery(25))
  return (
    <Panel aria-labelledby="audit-h" className="overflow-hidden">
      <PanelHeader id="audit-h" title="Audit log" description="Most recent 25 events · append-only" />
      {q.isError ? (
        <div className="p-4">
          <ErrorState error={q.error} title="Audit log unavailable" />
        </div>
      ) : !q.data ? (
        <div className="space-y-2 p-5">
          {[0, 1, 2].map((i) => (
            <Skeleton key={i} className="h-9" />
          ))}
        </div>
      ) : q.data.length === 0 ? (
        <EmptyState icon={ScrollText} title="No audit events" />
      ) : (
        <section className="overflow-x-auto" tabIndex={0} aria-label="Audit events table">
          <table className="w-full text-dense">
            <caption className="sr-only">Audit events</caption>
            <thead className="bg-surface-2 text-left text-caption text-fg-muted">
              <tr>
                <th scope="col" className="px-4 py-2 font-medium">Time</th>
                <th scope="col" className="px-4 py-2 font-medium">Action</th>
                <th scope="col" className="px-4 py-2 font-medium">Outcome</th>
                <th scope="col" className="px-4 py-2 font-medium">Actor</th>
                <th scope="col" className="px-4 py-2 font-medium">Target</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {q.data.map((e) => (
                <tr key={e.id} className="hover:bg-surface-2/60">
                  <td className="px-4 py-2 font-mono tabular whitespace-nowrap text-fg-muted">{formatTimestamp(e.ts)}</td>
                  <td className="px-4 py-2 font-mono text-fg">{e.action}</td>
                  <td className="px-4 py-2">
                    <span className={cn('inline-flex items-center gap-1.5 whitespace-nowrap', e.outcome === 'success' ? 'text-fg-muted' : 'text-negative')}>
                      {e.outcome === 'success' ? '✓' : '✕'} {e.outcome}
                    </span>
                  </td>
                  <td className="max-w-40 truncate px-4 py-2 font-mono text-fg-muted" title={e.actor}>
                    {e.actor.length > 20 ? shortHash(e.actor, 8) : e.actor}
                  </td>
                  <td className="max-w-56 truncate px-4 py-2 text-fg-muted" title={e.target ?? undefined}>
                    {e.target ?? '—'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
    </Panel>
  )
}
