import { useQuery } from '@tanstack/react-query'
import { Link, createFileRoute } from '@tanstack/react-router'
import {
  ArrowRight,
  BriefcaseBusiness,
  Check,
  CircleCheck,
  CircleX,
  Database,
  KeyRound,
  Lock,
  ShieldCheck,
  UserRound,
} from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { ErrorState } from '@/components/states/states'
import { Badge, Dot, Field, Panel, PanelHeader, Skeleton } from '@/components/ui/primitives'
import { requireLab } from '@/lib/access'
import { cn } from '@/lib/cn'
import { formatEt, formatTimestamp, relativeTime, shortHash } from '@/lib/format'
import {
  chainVerifyQuery,
  dataSourcesQuery,
  marketStatusQuery,
  readinessQuery,
  systemInfoQuery,
} from '@/lib/queries'

export const Route = createFileRoute('/_app/system')({
  beforeLoad: requireLab,
  component: SystemPage,
})

const CHECK_LABEL: Record<string, { label: string; help: string }> = {
  database: { label: 'Database', help: 'PostgreSQL reachable' },
  singleton_lock: { label: 'Single-instance lock', help: 'ADR-029 advisory lock held by this process' },
  singleton_duties: { label: 'Singleton duties', help: 'Scheduler, event bus and stream manager running' },
}

function greeting(now: Date): string {
  const h = now.getHours()
  return h < 12 ? 'Good morning' : h < 18 ? 'Good afternoon' : 'Good evening'
}

function SystemPage() {
  const { session } = Route.useRouteContext()
  const info = useQuery(systemInfoQuery)
  const [now] = useState(() => new Date())
  const firstName = session.user.display_name.split(/\s+/)[0]
  return (
    <>
      <div className="mb-8 flex flex-col gap-1">
        <p className="font-mono text-caption text-fg-subtle">
          {new Intl.DateTimeFormat('en-US', { weekday: 'long', month: 'long', day: 'numeric', year: 'numeric' }).format(now)}
        </p>
        <h1 className="text-page font-semibold text-fg sm:text-hero">
          {greeting(now)}
          {firstName ? `, ${firstName}` : ''}
        </h1>
        <p className="max-w-2xl text-body-sm text-fg-muted">
          Service health and diagnostics for the technical team (build {info.data?.phase ?? '—'}). Nothing on this
          page is simulated.
        </p>
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <SystemHealth />
        <MarketClock />
        <ChainIntegrity />
      </div>

      <div className="mt-4 grid gap-4 lg:grid-cols-[1.6fr_1fr]">
        <GettingStarted />
        <DataSourcesSummary />
      </div>
    </>
  )
}

function StatusLine({ ok, label, help }: { ok: boolean; label: string; help: string }) {
  return (
    <li className="flex items-center gap-3 py-2.5">
      {ok ? (
        <CircleCheck aria-hidden className="size-4 shrink-0 text-positive" />
      ) : (
        <CircleX aria-hidden className="size-4 shrink-0 text-negative" />
      )}
      <div className="min-w-0 flex-1">
        <p className="text-body-sm text-fg">{label}</p>
        <p className="truncate text-caption text-fg-muted">{help}</p>
      </div>
      <span className={cn('text-dense font-medium', ok ? 'text-positive' : 'text-negative')}>{ok ? 'OK' : 'Failing'}</span>
    </li>
  )
}

function SystemHealth() {
  const ready = useQuery(readinessQuery)
  const info = useQuery(systemInfoQuery)
  return (
    <Panel aria-labelledby="health-h">
      <PanelHeader
        id="health-h"
        title="System health"
        description="Live readiness checks from the server"
        actions={
          ready.data ? (
            <Badge tone={ready.data.ready ? 'positive' : 'negative'}>
              <Dot tone={ready.data.ready ? 'positive' : 'negative'} /> {ready.data.ready ? 'Ready' : 'Not ready'}
            </Badge>
          ) : null
        }
      />
      <div className="px-5 pb-3">
        {ready.isError ? (
          <ErrorState error={ready.error} title="Readiness unavailable" className="mt-3" onRetry={() => void ready.refetch()} />
        ) : !ready.data ? (
          <div className="space-y-3 py-3">
            <Skeleton className="h-9" />
            <Skeleton className="h-9" />
            <Skeleton className="h-9" />
          </div>
        ) : (
          <ul className="divide-y divide-line">
            {ready.data.checks.map((c) => {
              const meta = CHECK_LABEL[c.name] ?? { label: c.name, help: '' }
              return <StatusLine key={c.name} ok={c.ok} label={meta.label} help={c.detail ?? meta.help} />
            })}
          </ul>
        )}
        {info.data ? (
          <p className="border-t border-line pt-3 font-mono text-caption text-fg-subtle">
            v{info.data.version} · {info.data.environment} · role={info.data.role} · copilot{' '}
            {info.data.copilot_enabled ? 'on' : 'off'}
          </p>
        ) : null}
      </div>
    </Panel>
  )
}

function MarketClock() {
  const q = useQuery(marketStatusQuery)
  const d = q.data
  const open = d?.state === 'open'
  return (
    <Panel aria-labelledby="clock-h">
      <PanelHeader id="clock-h" title="Market clock" description="NYSE schedule (XNYS)" />
      <div className="px-5 py-4">
        {q.isError ? (
          <ErrorState error={q.error} title="Market clock unavailable" onRetry={() => void q.refetch()} />
        ) : !d ? (
          <div className="space-y-3">
            <Skeleton className="h-8 w-40" />
            <Skeleton className="h-24" />
          </div>
        ) : (
          <>
            <div className="flex items-center gap-2.5">
              <Dot tone={open ? 'positive' : 'neutral'} pulse={open} />
              <p className="text-section font-semibold text-fg">{open ? 'Open' : 'Closed'}</p>
              <span className="text-dense text-fg-muted">
                {
                  { session: 'regular session', pre_open: 'pre-market', after_close: 'after hours', weekend: 'weekend', holiday: 'exchange holiday' }[
                    d.reason
                  ]
                }
              </span>
              {d.is_early_close ? <Badge tone="warning">Early close</Badge> : null}
            </div>
            <dl className="mt-3 divide-y divide-line">
              <Field label="Exchange time" mono>
                {formatEt(d.now_et, { weekday: true })}
              </Field>
              <Field label={open ? 'Closes' : 'Next open'} mono>
                {open ? formatEt(d.next_close_et) : formatEt(d.next_open_et, { weekday: true })}
              </Field>
              <Field label="Next close" mono>
                {formatEt(d.next_close_et, { weekday: true })}
              </Field>
            </dl>
            <p className="mt-2 text-caption text-fg-subtle">
              Computed from the published schedule ({d.source} {d.library_version}). A calendar, not market data.
            </p>
          </>
        )}
      </div>
    </Panel>
  )
}

function ChainIntegrity() {
  const q = useQuery(chainVerifyQuery)
  const d = q.data
  return (
    <Panel aria-labelledby="chain-h">
      <PanelHeader
        id="chain-h"
        title="Decision-record chain"
        description="SHA-256 hash chain, verified now"
        actions={
          <Link to="/governance" className="inline-flex items-center gap-1 text-dense text-accent hover:underline">
            Open <ArrowRight aria-hidden className="size-3.5" />
          </Link>
        }
      />
      <div className="px-5 py-4">
        {q.isError ? (
          <ErrorState error={q.error} title="Verification failed to run" onRetry={() => void q.refetch()} />
        ) : !d ? (
          <div className="space-y-3">
            <Skeleton className="h-8 w-40" />
            <Skeleton className="h-24" />
          </div>
        ) : (
          <>
            <div className="flex items-center gap-2.5">
              {d.ok ? (
                <ShieldCheck aria-hidden className="size-5 text-positive" />
              ) : (
                <CircleX aria-hidden className="size-5 text-negative" />
              )}
              <p className={cn('text-section font-semibold', d.ok ? 'text-fg' : 'text-negative')}>
                {d.ok ? 'Intact' : `Broken at #${d.first_broken_seq}`}
              </p>
            </div>
            <dl className="mt-3 divide-y divide-line">
              <Field label="Records checked" mono>
                {d.records_checked}
              </Field>
              <Field label="Head" mono>
                {d.head_seq ? `#${d.head_seq} · ${shortHash(d.head_hash, 12)}` : '—'}
              </Field>
              <Field label="Verified" mono>
                <span title={formatTimestamp(d.verified_at)}>{relativeTime(d.verified_at)}</span>
              </Field>
            </dl>
            {!d.ok && d.reason ? <p className="mt-2 text-dense text-negative">{d.reason}</p> : null}
          </>
        )}
      </div>
    </Panel>
  )
}

function Step({
  done,
  icon,
  title,
  phase,
  children,
  action,
}: {
  done?: boolean
  icon: ReactNode
  title: string
  phase?: string
  children: ReactNode
  action?: ReactNode
}) {
  const locked = !done && !!phase
  return (
    <li className="flex gap-4 py-4">
      <span
        className={cn(
          'flex size-9 shrink-0 items-center justify-center rounded-full border',
          done ? 'border-transparent bg-accent-weak text-accent' : 'border-line bg-surface-2 text-fg-muted',
        )}
      >
        {done ? <Check aria-hidden className="size-4" /> : icon}
      </span>
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-2">
          <p className={cn('text-body-sm font-medium', locked ? 'text-fg-muted' : 'text-fg')}>{title}</p>
          {done ? <Badge tone="positive">Done</Badge> : null}
          {locked ? (
            <Badge>
              <Lock aria-hidden className="size-3" /> {phase}
            </Badge>
          ) : null}
        </div>
        <div className="mt-0.5 text-dense text-fg-muted">{children}</div>
        {action ? <div className="mt-2">{action}</div> : null}
      </div>
    </li>
  )
}

function GettingStarted() {
  const sources = useQuery(dataSourcesQuery)
  const configured = sources.data?.filter((p) => p.requires_credentials && p.credentials_configured).length ?? 0
  const needing = sources.data?.filter((p) => p.requires_credentials).length ?? 0
  return (
    <Panel aria-labelledby="start-h">
      <PanelHeader id="start-h" title="Getting started" description="The path from account to first reviewed portfolio" />
      <ol className="divide-y divide-line px-5">
        <Step done icon={<UserRound aria-hidden className="size-4" />} title="Account created">
          You are signed in with a server-side session. Sign-ins are recorded in the audit log.
        </Step>
        <Step
          done={sources.data ? configured === needing && needing > 0 : false}
          icon={<KeyRound aria-hidden className="size-4" />}
          title="Connect market-data providers"
          action={
            <Link to="/data-sources" className="inline-flex items-center gap-1 text-dense text-accent hover:underline">
              Review data sources <ArrowRight aria-hidden className="size-3.5" />
            </Link>
          }
        >
          {sources.data
            ? `${configured} of ${needing} providers that need a key have one in the local .env. Keys stay on the server and are never shown here.`
            : 'Checking provider configuration…'}
        </Step>
        <Step icon={<UserRound aria-hidden className="size-4" />} title="Build your investor profile" phase="P3">
          A short consultation that asks only what it needs (backward chaining) and explains the result.
        </Step>
        <Step icon={<BriefcaseBusiness aria-hidden className="size-4" />} title="Create your first portfolio" phase="P2">
          Import holdings or build from your profile; risk, optimisation and scenarios become tabs of the workspace.
        </Step>
      </ol>
    </Panel>
  )
}

function DataSourcesSummary() {
  const q = useQuery(dataSourcesQuery)
  return (
    <Panel aria-labelledby="ds-h">
      <PanelHeader
        id="ds-h"
        title="Data sources"
        description="Provider registry (no market data is loaded in P0)"
        actions={
          <Link to="/data-sources" className="inline-flex items-center gap-1 text-dense text-accent hover:underline">
            All <ArrowRight aria-hidden className="size-3.5" />
          </Link>
        }
      />
      <div className="px-5 py-2">
        {q.isError ? (
          <ErrorState error={q.error} title="Registry unavailable" className="my-2" />
        ) : !q.data ? (
          <div className="space-y-3 py-3">
            {[0, 1, 2, 3].map((i) => (
              <Skeleton key={i} className="h-8" />
            ))}
          </div>
        ) : (
          <ul className="divide-y divide-line">
            {q.data.map((p) => {
              const ready = !p.requires_credentials || p.credentials_configured
              return (
                <li key={p.provider_id} className="flex items-center gap-3 py-2.5">
                  <Database aria-hidden className="size-4 shrink-0 text-fg-subtle" />
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-body-sm text-fg">{p.display_name.split(' (')[0]}</p>
                    <p className="truncate text-caption text-fg-muted">{p.role}</p>
                  </div>
                  <span className="flex items-center gap-1.5 text-caption text-fg-muted">
                    <Dot tone={ready ? 'accent' : 'neutral'} />
                    {!p.requires_credentials ? 'No key needed' : p.credentials_configured ? 'Key present' : 'No key'}
                  </span>
                </li>
              )
            })}
          </ul>
        )}
      </div>
    </Panel>
  )
}
