import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, createFileRoute } from '@tanstack/react-router'
import * as Dialog from '@radix-ui/react-dialog'
import { ArrowRight, ArrowUp, ArrowUpRight, Check, ChevronDown, Copy, RotateCcw, Sparkles, Square, Trash2, X } from 'lucide-react'
import { useEffect, useMemo, useRef, useState, type KeyboardEvent, type RefObject } from 'react'
import { QuantaraMark } from '@/components/brand/mark'
import { HistoryIcon, NewChatIcon } from '@/components/brand/nav-icons'
import { AdvisorBlock } from '@/components/investor/advisor-blocks'
import { ContentView } from '@/components/investor/advisor-content'
import { starterSuggestions, type Suggestion } from '@/components/investor/advisor-suggestions'
import { Markdown, markdownToPlain } from '@/components/investor/markdown'
import { AssetLogo } from '@/components/market/market-bits'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/cn'
import {
  advisorStatusQuery,
  forgetAdvisorConversation,
  portfolioQuery,
  portfoliosQuery,
  streamAdvisor,
  type AdvisorProgress,
  type AdvisorReply,
  AdvisorStreamError,
} from '@/lib/domain'
import { formatPercent, relativeTime } from '@/lib/format'
import { conversationsQuery } from '@/lib/account'
import { api, unwrap } from '@/lib/api/client'
import { sessionQuery } from '@/lib/queries'

export const Route = createFileRoute('/_app/advisor')({
  component: AdvisorPage,
  validateSearch: (s: Record<string, unknown>): { portfolio?: string; ask?: string } => ({
    ...(typeof s.portfolio === 'string' ? { portfolio: s.portfolio } : {}),
    ...(typeof s.ask === 'string' ? { ask: s.ask.slice(0, 500) } : {}),
  }),
})

type Turn = { role: 'user'; content: string } | { role: 'assistant'; reply: AdvisorReply }
interface Conversation {
  id: string
  title: string
  portfolioId: string | null
  turns: Turn[]
  updatedAt: string
  /** The server's conversation (its evidence memory); expires after inactivity. */
  serverId?: string | null
}

// Saved chats live in the investor's account on the server (so they follow them across devices)
// and are display history only: numbers in new answers still come only from tools. The server also
// keeps each conversation's analysis results ("evidence") in memory for a limited time so that
// follow-up questions can refer to them; deleting a chat deletes both.
// Chats that older versions kept in this browser are moved to the account once, then removed here.
function storageKey(userId: string | undefined) {
  return userId ? `quantara.advisor.v2.${userId}` : null
}
function readList(key: string): Conversation[] {
  try {
    const raw = window.localStorage.getItem(key)
    const parsed = raw ? (JSON.parse(raw) as Conversation[]) : []
    return Array.isArray(parsed) ? parsed : []
  } catch {
    return []
  }
}
function loadSaved(key: string | null): Conversation[] {
  if (!key) return []
  const list = readList(key)
  // Chats saved by Advisor 1.0 still open (their answers render with the 1.0 blocks).
  const old = readList(key.replace('.v2.', '.v1.'))
  const ids = new Set(list.map((c) => c.id))
  return [...list, ...old.filter((c) => !ids.has(c.id))]
}
function clearLocal(key: string) {
  try {
    window.localStorage.removeItem(key)
    window.localStorage.removeItem(key.replace('.v2.', '.v1.'))
  } catch {
    /* storage blocked */
  }
}
type SavedBody = { portfolioId: string | null; turns: Turn[]; serverId?: string | null }
async function putChat(c: Conversation) {
  const body: SavedBody = { portfolioId: c.portfolioId, turns: c.turns, serverId: c.serverId ?? null }
  await unwrap(
    api.PUT('/api/v1/account/conversations/{cid}', {
      params: { path: { cid: c.id } },
      body: { title: c.title.slice(0, 160) || 'Chat', body: body as unknown as Record<string, unknown> },
    }),
  )
}
async function getChat(id: string): Promise<Conversation> {
  const r = await unwrap(api.GET('/api/v1/account/conversations/{cid}', { params: { path: { cid: id } } }))
  const b = r.body as unknown as SavedBody
  return { id: r.id, title: r.title, updatedAt: r.updated_at, portfolioId: b.portfolioId ?? null, turns: b.turns ?? [], serverId: b.serverId ?? null }
}
const newId = () => (typeof crypto !== 'undefined' && 'randomUUID' in crypto ? crypto.randomUUID() : String(Date.now()))

function CopyButton({ text }: { text: string }) {
  const [done, setDone] = useState(false)
  return (
    <button
      type="button"
      onClick={() => {
        void navigator.clipboard?.writeText(text).then(() => {
          setDone(true)
          setTimeout(() => setDone(false), 1500)
        })
      }}
      className="inline-flex h-8 items-center gap-1 rounded-md px-2 text-caption text-fg-muted hover:bg-surface-2 hover:text-fg"
    >
      {done ? <Check aria-hidden className="size-3.5 text-positive" /> : <Copy aria-hidden className="size-3.5" />}
      {done ? 'Copied' : 'Copy'}
    </button>
  )
}

function SuggestionChip({ s, onAsk, size = 'chip' }: { s: Suggestion; onAsk: (q: string) => void; size?: 'chip' | 'card' | 'row' }) {
  if (size === 'row') {
    const row = 'flex min-h-12 w-full items-center gap-3 py-3 text-left text-body-sm leading-snug text-fg active:bg-surface-2/60'
    const body = (
      <>
        <span className="min-w-0 flex-1">{s.text}</span>
        <ArrowUpRight aria-hidden className="size-4 shrink-0 text-fg-subtle" />
      </>
    )
    return s.to ? (
      <Link to={s.to} className={row}>
        {body}
      </Link>
    ) : (
      <button type="button" onClick={() => onAsk(s.text)} className={row}>
        {body}
      </button>
    )
  }
  const cls =
    size === 'card'
      ? 'group flex min-h-11 w-full items-center gap-2 rounded-xl border border-line bg-surface px-3 py-2 text-left text-dense leading-snug text-fg shadow-[0_1px_2px_rgba(16,24,40,0.04)] transition-colors hover:border-accent hover:bg-accent-weak/40'
      : 'inline-flex min-h-9 max-w-full items-center gap-1.5 rounded-full border border-line bg-surface px-3 py-1.5 text-left text-dense leading-snug text-fg-muted transition-colors hover:border-accent hover:text-accent'
  const Icon = s.to ? ArrowRight : Sparkles
  const icon = size === 'card' ? <Icon aria-hidden className="size-3.5 shrink-0 text-fg-subtle group-hover:text-accent" /> : null
  return s.to ? (
    <Link to={s.to} className={cls}>
      {icon}
      <span className="min-w-0 flex-1">{s.text}</span>
    </Link>
  ) : (
    <button type="button" onClick={() => onAsk(s.text)} className={cls}>
      {icon}
      <span className="min-w-0 flex-1">{s.text}</span>
    </button>
  )
}

function Details({ reply }: { reply: AdvisorReply }) {
  const d = reply.details
  const g = reply.grounding
  if (!d && !g) return null
  const checked = g ? g.verified + g.derived + (g.given ?? 0) : 0
  return (
    <details className="group mt-1 rounded-lg text-caption text-fg-muted">
      <summary className="inline-flex h-8 cursor-pointer list-none items-center gap-1 rounded-md px-2 hover:bg-surface-2 hover:text-fg">
        <ChevronDown aria-hidden className="size-3.5 transition-transform group-open:rotate-180" /> How this answer was made
      </summary>
      <div className="mt-1 space-y-2 rounded-lg border border-line bg-surface px-3 py-2.5">
        <p>
          {reply.mode === 'ai' ? 'Written by the AI advisor from Quantara’s analysis.' : 'Answered by Quantara’s built-in analysis (no AI model).'}{' '}
          {d?.steps?.length ? `Analysis used: ${d.steps.join(', ')}.` : 'No analysis was needed.'}
        </p>
        {g && g.claims > 0 ? (
          <p>
            {checked} of {g.claims} figures matched Quantara’s results{g.examples ? `; ${g.examples} were labelled examples` : ''}.
          </p>
        ) : null}
        {d?.evidence?.length ? (
          <ul className="space-y-0.5">
            {d.evidence.map((e) => (
              <li key={e.id} className={cn(!e.valid && 'line-through')}>
                <span className="figure font-semibold text-fg">{e.id}</span> · {e.label}
                {e.as_of ? ` · as of ${e.as_of}` : ''}
              </li>
            ))}
          </ul>
        ) : null}
        {d?.removed?.length ? <p>Removed because it could not be verified: {d.removed.map((s) => `“${s}”`).join(' ')}</p> : null}
        {d?.invalidated?.length ? <p>Out of date since earlier in this chat: {d.invalidated.join('; ')}</p> : null}
        {d?.dropped_visuals?.length ? <p>Visuals not shown: {d.dropped_visuals.length}</p> : null}
        {d?.latency_ms ? (
          <p className="text-fg-subtle">
            Answered in {(d.latency_ms / 1000).toFixed(1)} s{reply.record_id ? ' · logged in Quantara’s decision record' : ''}
          </p>
        ) : null}
      </div>
    </details>
  )
}

function Answer({ reply, onRetry, busy, onAsk }: { reply: AdvisorReply; onRetry?: () => void; busy: boolean; onAsk: (q: string) => void }) {
  // Figures the grounding check could not match are marked in the text (AI answers only).
  const unverified = reply.mode === 'ai' ? (reply.grounding?.unverified ?? []) : []
  const content = reply.content ?? []
  const legacy = content.length === 0 // saved before Advisor 2.0
  const plain = legacy ? reply.text : content.filter((b) => b.type === 'text' || b.type === undefined).map((b) => ('markdown' in b ? b.markdown : '')).join('\n\n')
  return (
    <article className="flex gap-3" aria-label="Advisor answer">
      <span className="mt-0.5 hidden size-8 shrink-0 items-center justify-center rounded-full bg-navy text-navy-fg sm:flex">
        <QuantaraMark className="size-4 text-navy-fg" title="" />
      </span>
      <div className="min-w-0 flex-1">
        <p className="flex items-center gap-2 pt-1 text-caption text-fg-subtle">
          <span aria-hidden className="flex size-6 items-center justify-center rounded-full bg-navy sm:hidden">
            <QuantaraMark className="size-3 text-navy-fg" title="" />
          </span>
          <span className="font-semibold text-fg">Quantara</span>
          {reply.mode === 'guided' ? <span>· built-in analysis</span> : null}
        </p>
        <div className="mt-2 min-w-0">
          {legacy ? (
            <>
              <Markdown text={reply.text} highlight={unverified} className="max-w-[68ch]" />
              {(reply.blocks ?? []).map((b, i) => (
                <AdvisorBlock key={i} block={b as Record<string, unknown> & { type: string }} />
              ))}
            </>
          ) : (
            content.map((b, i) => <ContentView key={i} block={b} highlight={unverified} />)
          )}
        </div>
        {(reply.notices ?? []).length ? (
          <div className="mt-3 space-y-1.5">
            {(reply.notices ?? []).map((n) => (
              <p key={n} className="rounded-md bg-warning-weak px-2.5 py-1.5 text-caption text-warning">
                {n}
              </p>
            ))}
          </div>
        ) : null}
        <div className="mt-1.5 flex flex-wrap items-start gap-1">
          <CopyButton text={markdownToPlain(plain)} />
          {onRetry ? (
            <button
              type="button"
              disabled={busy}
              onClick={onRetry}
              className="inline-flex h-8 items-center gap-1 rounded-md px-2 text-caption text-fg-muted hover:bg-surface-2 hover:text-fg disabled:opacity-50"
            >
              <RotateCcw aria-hidden className="size-3.5" /> Retry
            </button>
          ) : null}
          <Details reply={reply} />
        </div>
        {onRetry && (reply.suggestions ?? []).length ? (
          <div className="mt-2 flex flex-wrap gap-2">
            {(reply.suggestions ?? []).slice(0, 2).map((s) => (
              <SuggestionChip key={s} s={{ text: s }} onAsk={onAsk} />
            ))}
          </div>
        ) : null}
      </div>
    </article>
  )
}

function HistoryList({
  list,
  activeId,
  onOpen,
  onDelete,
  onNew,
}: {
  list: Conversation[]
  activeId: string
  onOpen: (c: Conversation) => void
  onDelete: (id: string) => void
  onNew: () => void
}) {
  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="p-3">
        <Button variant="primary" className="w-full" onClick={onNew}>
          <NewChatIcon aria-hidden /> New chat
        </Button>
      </div>
      <p className="px-4 pb-1 text-caption font-medium text-fg-subtle">Recent · saved to your account</p>
      {list.length === 0 ? (
        <p className="px-4 py-3 text-dense text-fg-muted">Your conversations will appear here.</p>
      ) : (
        <ul className="min-h-0 flex-1 space-y-0.5 overflow-y-auto px-2 pb-3">
          {list.map((c) => (
            <li key={c.id} className="group relative">
              <button
                type="button"
                onClick={() => onOpen(c)}
                aria-current={c.id === activeId ? 'true' : undefined}
                className={cn(
                  'block w-full rounded-lg py-2 pr-9 pl-3 text-left',
                  c.id === activeId ? 'bg-accent-weak' : 'hover:bg-surface-2',
                )}
              >
                <span className="block truncate text-dense font-medium text-fg">{c.title}</span>
                <span className="block text-caption text-fg-subtle">{relativeTime(c.updatedAt)}</span>
              </button>
              <button
                type="button"
                aria-label={`Delete conversation: ${c.title}`}
                onClick={() => onDelete(c.id)}
                className="absolute top-1/2 right-1 flex size-8 -translate-y-1/2 items-center justify-center rounded-md text-fg-subtle opacity-100 hover:bg-surface hover:text-negative lg:opacity-0 lg:group-hover:opacity-100 lg:focus:opacity-100"
              >
                <Trash2 aria-hidden className="size-3.5" />
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

function PortfolioContext({ portfolioId }: { portfolioId: string | null }) {
  const p = useQuery({ ...portfolioQuery(portfolioId ?? ''), enabled: !!portfolioId })
  return (
    <div className="space-y-4 p-4">
      {portfolioId && p.data ? (
        <div>
          <p className="text-caption font-medium text-fg-subtle">Talking about</p>
          <Link
            to="/portfolios/$portfolioId"
            params={{ portfolioId }}
            className="mt-0.5 block text-body-sm font-semibold text-fg hover:text-accent"
          >
            {p.data.name}
          </Link>
          <ul className="mt-3 space-y-2">
            {p.data.holdings.slice(0, 8).map((h) => (
              <li key={h.symbol} className="flex items-center gap-2.5">
                <AssetLogo item={h} size="sm" />
                <span className="min-w-0 flex-1">
                  <span className="figure block text-dense font-semibold text-fg">{h.symbol}</span>
                  <span className="block truncate text-caption text-fg-muted">{h.name}</span>
                </span>
                <span className="text-dense font-medium text-fg tabular-nums">{formatPercent(h.weight, { dp: 1 })}</span>
              </li>
            ))}
          </ul>
          {p.data.holdings.length > 8 ? (
            <p className="mt-2 text-caption text-fg-subtle">and {p.data.holdings.length - 8} more</p>
          ) : null}
        </div>
      ) : (
        <p className="text-dense text-fg-muted">
          No portfolio selected. <Link to="/portfolios/new" className="text-accent underline">Build one</Link> to get answers about it.
        </p>
      )}
      <details className="group rounded-xl border border-line">
        <summary className="flex cursor-pointer list-none items-center justify-between px-3 py-2.5 text-dense font-medium text-fg">
          How the advisor works
          <ChevronDown aria-hidden className="size-4 text-fg-muted transition-transform group-open:rotate-180" />
        </summary>
        <ul className="list-disc space-y-2 border-t border-line py-3 pr-3 pl-7 text-dense text-fg-muted marker:text-fg-subtle">
          <li>Ask in your own words. You can watch each step of the analysis as it runs.</li>
          <li>Every figure comes from Quantara’s own analysis of your portfolio and is checked before you see it.</li>
          <li>The advisor can prepare a change, but nothing changes until you approve it.</li>
          <li>Deleting a conversation deletes everything kept from it.</li>
        </ul>
      </details>
    </div>
  )
}

/**
 * Phones: keeps the conversation and composer above the on-screen keyboard. Browsers that resize
 * the page for the keyboard need nothing; iOS Safari only shrinks the visual viewport, so its
 * height is measured and exposed as `--kb` (the space the keyboard covers).
 */
function useKeyboardInset(target: RefObject<HTMLElement | null>, scroller: RefObject<HTMLElement | null>) {
  useEffect(() => {
    const vv = window.visualViewport
    if (!vv) return
    const update = () => {
      const kb = Math.max(0, Math.round(window.innerHeight - vv.height - vv.offsetTop))
      const box = scroller.current
      const atEnd = box ? box.scrollHeight - box.scrollTop - box.clientHeight < 120 : false
      target.current?.style.setProperty('--kb', `${kb}px`)
      if (box && atEnd) requestAnimationFrame(() => box.scrollTo({ top: box.scrollHeight }))
    }
    update()
    vv.addEventListener('resize', update)
    vv.addEventListener('scroll', update)
    return () => {
      vv.removeEventListener('resize', update)
      vv.removeEventListener('scroll', update)
    }
  }, [target, scroller])
}

function AdvisorPage() {
  const search = Route.useSearch()
  const session = useQuery(sessionQuery)
  const status = useQuery(advisorStatusQuery)
  const queryClient = useQueryClient()
  const portfolios = useQuery(portfoliosQuery)
  const [pending, setPending] = useState(false)
  const [progress, setProgress] = useState<AdvisorProgress[]>([])
  const abort = useRef<AbortController | null>(null)
  useEffect(() => () => abort.current?.abort(), [])
  const key = storageKey(session.data?.user.id)
  const chats = useQuery(conversationsQuery)
  const saved: Conversation[] = (chats.data ?? []).map((c) => ({ id: c.id, title: c.title, updatedAt: c.updated_at, portfolioId: null, turns: [] }))
  const refreshChats = () => void queryClient.invalidateQueries({ queryKey: conversationsQuery.queryKey })
  // One-time move of chats kept in this browser by earlier versions into the account.
  const migrated = useRef(false)
  useEffect(() => {
    if (!key || migrated.current) return
    migrated.current = true
    const local = loadSaved(key).filter((c) => c.turns.length > 0 && /^[A-Za-z0-9_-]{1,40}$/.test(c.id))
    if (local.length === 0) return
    void (async () => {
      for (const c of local.slice(0, 50)) await putChat(c)
      clearLocal(key)
      void queryClient.invalidateQueries({ queryKey: conversationsQuery.queryKey })
    })().catch(() => undefined) // kept locally; the move is retried next visit
  }, [key, queryClient])
  const [conv, setConv] = useState<Conversation>(() => ({
    id: newId(),
    title: 'New chat',
    portfolioId: search.portfolio ?? null,
    turns: [],
    updatedAt: new Date().toISOString(),
  }))
  // A question handed over from another screen is placed in the box, never sent automatically.
  const [draft, setDraft] = useState(search.ask ?? '')
  const [showHistory, setShowHistory] = useState(false)
  const [failed, setFailed] = useState<{ question: string; stopped: boolean; message?: string } | null>(null)
  const [loadError, setLoadError] = useState(false)
  const scroller = useRef<HTMLDivElement>(null)
  const shell = useRef<HTMLDivElement>(null)
  useKeyboardInset(shell, scroller)
  const input = useRef<HTMLTextAreaElement>(null)
  const list = portfolios.data ?? []
  const active = conv.portfolioId ?? list[0]?.id ?? null
  const turns = conv.turns
  const activePortfolio = useQuery({ ...portfolioQuery(active ?? ''), enabled: !!active })
  const holdings = active ? (activePortfolio.data?.holdings ?? null) : []
  const contextReady = !portfolios.isPending

  // Grow the composer with its content, up to a limit.
  const resize = (el: HTMLTextAreaElement | null) => {
    if (!el) return
    el.style.height = 'auto'
    el.style.height = `${Math.min(el.scrollHeight, 160)}px`
  }

  const persist = (c: Conversation) => {
    if (c.turns.length === 0) return
    void putChat(c).then(refreshChats, () => undefined) // not saved: the chat stays on screen
  }

  const send = (question: string, base: Turn[]) => {
    const history = base.map((t) =>
      t.role === 'user' ? { role: 'user' as const, content: t.content } : { role: 'assistant' as const, content: t.reply.text },
    )
    const withQ: Turn[] = [...base, { role: 'user', content: question }]
    const title = conv.turns.length === 0 || conv.title === 'New chat' ? question.slice(0, 60) : conv.title
    let current: Conversation = { ...conv, title, portfolioId: active, turns: withQ, updatedAt: new Date().toISOString() }
    setConv(current)
    setFailed(null)
    setProgress([])
    setPending(true)
    const ctl = new AbortController()
    abort.current = ctl
    let finished = false
    void streamAdvisor(
      {
        messages: [...history, { role: 'user' as const, content: question }].slice(-12),
        portfolio_id: active,
        conversation_id: conv.serverId ?? null,
      },
      (ev) => {
        if (ev.event === 'ack') {
          current = { ...current, serverId: ev.data.conversation_id }
          setConv(current)
        } else if (ev.event === 'progress') {
          setProgress((p) => {
            const i = p.findIndex((x) => x.tool === ev.data.tool && x.state === 'start')
            return i >= 0 && ev.data.state !== 'start' ? p.map((x, n) => (n === i ? ev.data : x)) : [...p, ev.data]
          })
        } else if (ev.event === 'final') {
          finished = true
          const reply = ev.data
          const done: Conversation = {
            ...current,
            serverId: reply.conversation_id ?? current.serverId,
            turns: [...withQ, { role: 'assistant' as const, reply }],
            updatedAt: new Date().toISOString(),
          }
          setConv(done)
          persist(done)
          void queryClient.invalidateQueries({ queryKey: advisorStatusQuery.queryKey })
        } else if (ev.event === 'error' || ev.event === 'cancelled') {
          finished = true
          setFailed({ question, stopped: ev.event === 'cancelled' })
        }
      },
      ctl.signal,
    )
      .catch((err: unknown) => {
        if (!finished) {
          finished = true
          const message = err instanceof AdvisorStreamError && err.status === 429 ? err.detail : undefined
          setFailed({ question, stopped: ctl.signal.aborted, message })
        }
      })
      .finally(() => {
        if (!finished) setFailed({ question, stopped: ctl.signal.aborted })
        if (abort.current === ctl) abort.current = null
        setPending(false)
      })
  }

  /** Stop the answer being prepared: the server cancels the turn and saves nothing. */
  const stop = () => abort.current?.abort()

  const ask = (q: string) => {
    const question = q.trim()
    // Wait until the portfolio in view is known, so the question is about the right portfolio.
    if (!question || pending || !contextReady) return
    setDraft('')
    if (input.current) input.current.style.height = 'auto'
    send(question, turns)
  }

  /** Ask the last question again, replacing the previous answer (or retrying a failed one). */
  const retry = () => {
    if (pending) return
    const lastUser = [...turns].reverse().findIndex((t) => t.role === 'user')
    if (lastUser < 0) return
    const idx = turns.length - 1 - lastUser
    const q = (turns[idx] as { content: string }).content
    send(q, turns.slice(0, idx))
  }

  const startNew = () => {
    setConv({ id: newId(), title: 'New chat', portfolioId: active, turns: [], updatedAt: new Date().toISOString() })
    abort.current?.abort()
    setFailed(null)
    setShowHistory(false)
    input.current?.focus()
  }
  const open = (c: Conversation) => {
    abort.current?.abort()
    setFailed(null)
    setShowHistory(false)
    if (c.turns.length > 0) return setConv(c)
    setConv({ ...c, turns: [] })
    setLoadError(false)
    void getChat(c.id).then(setConv, () => setLoadError(true))
  }
  const remove = (id: string) => {
    const local = conv.id === id ? conv : undefined
    const forget = (sid: string | null | undefined) => {
      if (sid) void forgetAdvisorConversation(sid).catch(() => undefined)
    }
    if (local) forget(local.serverId)
    else void getChat(id).then((c) => forget(c.serverId), () => undefined)
    void unwrap(api.DELETE('/api/v1/account/conversations/{cid}', { params: { path: { cid: id } } })).finally(refreshChats)
    if (id === conv.id) startNew()
  }

  const onKey = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault()
      ask(draft)
    }
  }

  // Configured is not the same as reachable: if the latest answer had to fall back, say so.
  const lastReply = [...turns].reverse().find((t) => t.role === 'assistant') as { reply: AdvisorReply } | undefined
  const aiState = !status.data
    ? 'unknown'
    : !status.data.ai_available
      ? 'off'
      : status.data.degraded || (lastReply && lastReply.reply.mode === 'guided')
        ? 'down'
        : 'on'
  // Opening questions only before the conversation starts (and once the portfolio is known).
  const starters = turns.length === 0 && !pending && holdings !== null ? starterSuggestions(holdings) : []
  const lastAnswerIndex = useMemo(() => turns.map((t) => t.role).lastIndexOf('assistant'), [turns])

  // Larger screens: three columns filling the sheet exactly (60px header and the sheet's padding).
  // Phones: a full-bleed surface between the header and the tab bar; while typing, the tab bar
  // hides and the surface ends at the keyboard (`--kb`), so the composer is always in reach.
  return (
    <div
      ref={shell}
      className="max-md:fixed max-md:inset-x-0 max-md:top-[calc(60px+env(safe-area-inset-top))] max-md:bottom-[calc(59px+env(safe-area-inset-bottom))] max-md:z-20 max-md:flex max-md:flex-col max-md:bg-canvas max-md:[body:has(#advisor-input:focus)_&]:bottom-[var(--kb,0px)] md:-mt-2 md:grid md:h-[calc(100dvh-132px)] md:min-h-[26rem] md:gap-4 lg:grid-cols-[15rem_minmax(0,1fr)] xl:grid-cols-[15rem_minmax(0,1fr)_18rem]"
    >
      <aside aria-label="Conversation history" className="hidden min-h-0 overflow-hidden rounded-[var(--radius-panel)] border border-line bg-surface lg:block">
        <HistoryList list={saved} activeId={conv.id} onOpen={open} onDelete={remove} onNew={startNew} />
      </aside>

      <section
        aria-label="Conversation with the advisor"
        className="relative flex min-h-0 flex-1 flex-col overflow-clip md:rounded-[var(--radius-panel)] md:border md:border-line md:bg-surface-2/40"
      >
        <header className="flex h-14 shrink-0 items-center gap-1 border-b border-line px-1.5 md:h-auto md:gap-1.5 md:bg-surface md:px-4 md:py-2.5">
          <Button
            size="icon"
            variant="ghost"
            className="size-11 text-fg-muted lg:hidden"
            aria-label="Conversations"
            aria-haspopup="dialog"
            aria-expanded={showHistory}
            onClick={() => setShowHistory(true)}
          >
            <HistoryIcon aria-hidden className="size-[22px]" />
          </Button>
          <h1 className="mr-auto min-w-0 truncate text-body font-semibold text-fg max-md:sr-only">Advisor</h1>
          {list.length > 0 ? (
            <label className="relative flex min-w-0 flex-1 items-center justify-center gap-2 text-dense text-fg-muted md:flex-none">
              <span className="hidden md:inline">Portfolio</span>
              <span className="relative inline-flex min-w-0 items-center">
              <select
                value={active ?? ''}
                onChange={(e) => setConv((c) => ({ ...c, portfolioId: e.target.value }))}
                className="h-11 max-w-[13rem] min-w-0 appearance-none truncate rounded-lg bg-transparent pr-6 pl-2 text-center font-display text-[1.3rem] text-fg md:h-9 md:max-w-[11rem] md:border md:border-line md:bg-surface md:text-left md:font-sans md:text-dense"
                aria-label="Portfolio the advisor talks about"
              >
                {list.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
              <ChevronDown aria-hidden className="pointer-events-none absolute right-1 size-4 text-fg-subtle md:right-2" />
              </span>
            </label>
          ) : (
            <span className="flex-1 md:hidden" />
          )}
          {/* Only a state worth knowing is shown, in words; full-AI mode needs no badge. */}
          {aiState === 'off' || aiState === 'down' ? (
            <span
              className="hidden h-9 shrink-0 items-center gap-1.5 rounded-lg border border-line bg-surface px-2.5 text-caption text-fg-muted md:inline-flex"
              title={(aiState === 'down' ? status.data?.degraded : status.data?.message) ?? undefined}
            >
              <span aria-hidden className={cn('size-1.5 rounded-full', aiState === 'down' ? 'bg-warning' : 'bg-fg-subtle')} />
              {aiState === 'down' ? 'AI paused' : 'Guided'}
            </span>
          ) : null}
          <Button size="icon" variant="ghost" aria-label="New chat" className="size-11 text-fg-muted lg:hidden" onClick={startNew}>
            <NewChatIcon aria-hidden className="size-[22px]" />
          </Button>
        </header>

        <Dialog.Root open={showHistory} onOpenChange={setShowHistory}>
          <Dialog.Portal>
            <Dialog.Overlay className="fixed inset-0 z-40 bg-frame/40 backdrop-blur-[2px] lg:hidden" />
            <Dialog.Content
              aria-describedby={undefined}
              className="animate-sheet fixed inset-x-0 bottom-0 z-50 flex max-h-[85dvh] flex-col rounded-t-[1.25rem] bg-surface pb-[env(safe-area-inset-bottom)] shadow-[var(--shadow-overlay)] outline-none lg:hidden"
            >
              <span aria-hidden className="mx-auto mt-2.5 h-1 w-10 rounded-full bg-line-strong/50" />
              <div className="flex items-center justify-between px-4 pt-2">
                <Dialog.Title className="font-display text-[1.5rem] leading-none text-fg">Conversations</Dialog.Title>
                <Dialog.Close asChild>
                  <Button size="icon" variant="ghost" aria-label="Close" className="size-11">
                    <X aria-hidden />
                  </Button>
                </Dialog.Close>
              </div>
              <HistoryList list={saved} activeId={conv.id} onOpen={open} onDelete={remove} onNew={startNew} />
            </Dialog.Content>
          </Dialog.Portal>
        </Dialog.Root>

        <div ref={scroller} className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-4 py-5 sm:px-6" aria-live="polite">
          <div className="mx-auto flex min-h-full max-w-3xl flex-col gap-7">
          {turns.length === 0 ? (
            // Phones: the greeting and suggestions sit just above the composer, where the thumb is.
            <div className="mt-auto md:my-auto md:py-4 md:text-center">
              <img src="/art/ionic.webp" alt="" className="engraving mx-auto mb-4 hidden h-24 w-auto opacity-80 lg:block" />
              <p className="font-display text-[2rem] leading-[1.05] text-fg md:text-[1.875rem]">
                {activePortfolio.data ? (
                  <>
                    Ask about <em className="display-em">{activePortfolio.data.name}.</em>
                  </>
                ) : (
                  <>
                    Ask about your <em className="display-em">portfolio.</em>
                  </>
                )}
              </p>
              <p className="mt-2 text-body-sm text-fg-muted md:mx-auto md:mt-3 md:max-w-md">
                {status.data?.message ?? 'Risk, holdings, what-ifs or a term you want explained. Nothing changes without your approval.'}
              </p>
              {starters.length > 0 ? (
                <ul aria-label="Suggested questions" className="mt-5 divide-y divide-line border-y border-line md:hidden">
                  {starters.map((s) => (
                    <li key={s.text}>
                      <SuggestionChip s={s} onAsk={ask} size="row" />
                    </li>
                  ))}
                </ul>
              ) : null}
            </div>
          ) : null}
          {turns.map((t, i) =>
            t.role === 'user' ? (
              <div key={i} className="flex justify-end">
                <div className="max-w-[85%] rounded-2xl rounded-tr-md bg-accent px-4 py-2.5 text-accent-fg sm:max-w-[32rem]">
                  <p className="text-[0.9375rem] whitespace-pre-line">{t.content}</p>
                </div>
              </div>
            ) : (
              <Answer
                key={i}
                reply={t.reply}
                busy={pending}
                onRetry={i === lastAnswerIndex ? retry : undefined}
                onAsk={ask}
              />
            ),
          )}
          {pending ? (
            <output className="flex gap-3" aria-label="The advisor is working on an answer">
              <span className="mt-0.5 flex size-8 shrink-0 items-center justify-center rounded-full bg-navy">
                <QuantaraMark className="size-4 animate-pulse text-navy-fg" title="" />
              </span>
              <span className="min-w-0 flex-1 pt-1">
                {progress.length === 0 ? (
                  <span className="flex items-center gap-1.5 text-dense text-fg-muted">
                    Thinking
                    <span aria-hidden className="inline-flex gap-0.5">
                      <span className="size-1 animate-bounce rounded-full bg-fg-subtle [animation-delay:-0.3s]" />
                      <span className="size-1 animate-bounce rounded-full bg-fg-subtle [animation-delay:-0.15s]" />
                      <span className="size-1 animate-bounce rounded-full bg-fg-subtle" />
                    </span>
                  </span>
                ) : (
                  <ul className="space-y-1 text-dense">
                    {progress.map((s, n) => (
                      <li key={`${s.tool}-${n}`} className={cn('flex items-center gap-2', s.state === 'start' ? 'text-fg' : 'text-fg-muted')}>
                        {s.state === 'start' ? (
                          <span aria-hidden className="size-3 animate-spin rounded-full border-2 border-accent border-t-transparent" />
                        ) : s.state === 'done' ? (
                          <Check aria-hidden className="size-3 text-positive" />
                        ) : (
                          <X aria-hidden className="size-3 text-negative" />
                        )}
                        {s.label}
                        {s.state === 'error' ? ' (not available)' : ''}
                      </li>
                    ))}
                  </ul>
                )}
                <span aria-hidden className="mt-3 block space-y-2">
                  <span className="block h-3 w-11/12 animate-pulse rounded bg-surface-2" />
                  <span className="block h-3 w-9/12 animate-pulse rounded bg-surface-2" />
                </span>
              </span>
            </output>
          ) : null}
          {/* Keeps the newest message in view: only the message list scrolls, never the page. */}
          <div
            aria-hidden
            key={`${turns.length}-${pending}-${failed?.question ?? ''}-${progress.length}`}
            ref={(el) => {
              const box = scroller.current
              if (el && box) box.scrollTo({ top: box.scrollHeight, behavior: 'smooth' })
            }}
          />
          {loadError ? (
            <p role="alert" className="rounded-xl border border-negative/30 bg-negative-weak px-4 py-3 text-body-sm text-negative">
              This chat could not be opened. Check your connection and choose it again.
            </p>
          ) : null}
          {failed && !pending ? (
            <div className={cn('flex flex-wrap items-center gap-3 rounded-xl border px-4 py-3', failed.stopped ? 'border-line bg-surface' : 'border-negative/30 bg-negative-weak')} role="alert">
              <p className={cn('flex-1 text-body-sm', failed.stopped ? 'text-fg-muted' : 'text-negative')}>
                {failed.stopped
                  ? 'Stopped. Nothing was saved or changed.'
                  : (failed.message ?? 'The advisor could not answer just now. Your question is kept; try again in a moment.')}
              </p>
              <Button size="sm" onClick={retry}>
                <RotateCcw aria-hidden /> {failed.stopped ? 'Ask again' : 'Try again'}
              </Button>
            </div>
          ) : null}
          </div>
        </div>

        <div className="shrink-0 px-3 pt-2 pb-2 max-md:[body:has(#advisor-input:focus)_&]:pb-[max(0.5rem,calc(env(safe-area-inset-bottom)-var(--kb,0px)))] md:border-t md:border-line md:bg-surface md:px-4 md:pt-3 md:pb-3">
          {aiState === 'down' && status.data?.degraded ? (
            <output className="mx-auto mb-2 block max-w-3xl text-caption text-fg-muted">{status.data.degraded}</output>
          ) : null}
          {starters.length > 0 ? (
            <div className="mx-auto mb-3 hidden max-w-3xl md:block">
              <p className="mb-2 text-caption font-medium text-fg-subtle">Suggested for {activePortfolio.data?.name ?? 'you'}</p>
              <div className="grid grid-cols-2 gap-2">
                {starters.map((s) => (
                  <SuggestionChip key={s.text} s={s} onAsk={ask} size="card" />
                ))}
              </div>
            </div>
          ) : null}
          <form
            onSubmit={(e) => {
              e.preventDefault()
              ask(draft)
            }}
            className="mx-auto flex max-w-3xl items-end gap-2 rounded-[1.5rem] border border-line bg-surface p-1.5 pl-4 shadow-[0_1px_3px_rgba(16,24,40,0.06)] focus-within:border-accent focus-within:ring-2 focus-within:ring-accent/15 md:rounded-2xl md:pl-3.5"
          >
            <label htmlFor="advisor-input" className="sr-only">
              Ask about your portfolio
            </label>
            <textarea
              id="advisor-input"
              ref={input}
              rows={1}
              value={draft}
              onChange={(e) => {
                setDraft(e.target.value)
                resize(e.currentTarget)
              }}
              onKeyDown={onKey}
              placeholder={activePortfolio.data ? `Ask about ${activePortfolio.data.name}…` : 'Ask about your portfolio…'}
              maxLength={1000}
              className="max-h-40 min-h-9 min-w-0 flex-1 resize-none bg-transparent py-1.5 text-[1rem] leading-6 outline-none placeholder:text-fg-subtle"
            />
            {pending ? (
              <Button type="button" variant="secondary" size="icon" onClick={stop} aria-label="Stop the answer" className="rounded-full">
                <Square aria-hidden className="fill-current" />
              </Button>
            ) : (
              <Button type="submit" variant="primary" size="icon" disabled={!draft.trim() || !contextReady} aria-label="Send" className="rounded-full">
                <ArrowUp aria-hidden />
              </Button>
            )}
          </form>
          <p className="mx-auto mt-1.5 hidden max-w-3xl text-caption text-fg-subtle sm:block">
            Enter to send · Shift + Enter for a new line · Not financial advice
          </p>
        </div>
      </section>

      <aside aria-label="Portfolio context" className="hidden min-h-0 overflow-y-auto rounded-[var(--radius-panel)] border border-line bg-surface xl:block">
        <PortfolioContext portfolioId={active} />
      </aside>
    </div>
  )
}
