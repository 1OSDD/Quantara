import { keepPreviousData, queryOptions, useMutation, useQueryClient } from '@tanstack/react-query'
import type { paths } from './api/schema'
import { api, csrfHeaders, unwrap, type Schemas } from './api/client'

export type InstrumentSummary = Schemas['InstrumentSummary']
export type InstrumentDetail = Schemas['InstrumentDetail']
export type PriceHistory = Schemas['PriceHistory']
export type PortfolioOut = Schemas['PortfolioOut']
export type PortfolioDetail = Schemas['PortfolioDetail']
export type ProposalOut = Schemas['ProposalOut']
export type PortfolioAnalytics = Schemas['PortfolioAnalytics']
export type RiskView = Schemas['RiskView']
export type RiskInsight = Schemas['RiskInsight']
export type ProfileAssessment = Schemas['ProfileAssessment']
export type Question = Schemas['Question']
export type SavedProfile = Schemas['SavedProfile']
type OptimizationRaw = Schemas['OptimizationView']
const OPT_LISTS = ['alternatives', 'frontier', 'solvers', 'skipped', 'notes', 'constraints', 'assumptions', 'warnings'] as const
/** Optimisation result with every list present (the API omits empty defaults in its schema). */
export type OptimizationView = OptimizationRaw & Required<Pick<OptimizationRaw, (typeof OPT_LISTS)[number]>>
export type OptimizeIn = Schemas['OptimizeIn']
export type Alternative = Schemas['AlternativeOut']
export type CspRunIn = Schemas['CspRunIn']
export type CspRunOut = Schemas['CspRunOut']
export type HoldingIn = { symbol: string; weight: number }

export const RANGES = ['1M', '3M', '6M', 'YTD', '1Y', '3Y', '5Y', 'MAX'] as const
export type Range = (typeof RANGES)[number]
export const LOOKBACKS = ['1Y', '3Y', '5Y'] as const
export type Lookback = (typeof LOOKBACKS)[number]

/* ── Markets ─────────────────────────────────────────────────────────────────────────────── */

export type MarketPage = Schemas['MarketPage']
export type MarketOverview = Schemas['MarketOverview']
export type OverviewTile = Schemas['OverviewTile']
export type MarketCategory = NonNullable<
  NonNullable<NonNullable<paths['/api/v1/market/instruments']['get']['parameters']['query']>['category']>
>
export type MarketSort = NonNullable<
  NonNullable<NonNullable<paths['/api/v1/market/instruments']['get']['parameters']['query']>['sort']>
>

export const marketOverviewQuery = () =>
  queryOptions({
    queryKey: ['market-overview'],
    queryFn: () => unwrap(api.GET('/api/v1/market/overview')),
    staleTime: 60_000,
  })

export const marketPageQuery = (params: {
  category: MarketCategory
  sector?: string
  q?: string
  sort: MarketSort
  descending: boolean
  limit: number
  offset: number
}) =>
  queryOptions({
    queryKey: ['market-page', params],
    queryFn: () =>
      unwrap(
        api.GET('/api/v1/market/instruments', {
          params: { query: { ...params, sector: params.sector || undefined, q: params.q || undefined } },
        }),
      ),
    staleTime: 60_000,
    placeholderData: keepPreviousData,
  })

export const instrumentsQuery = (params: { q?: string; asset_class?: string; watchlist?: boolean }) =>
  queryOptions({
    queryKey: ['instruments', params],
    queryFn: () =>
      unwrap(
        api.GET('/api/v1/instruments', {
          params: {
            query: {
              q: params.q || undefined,
              asset_class: params.asset_class || undefined,
              watchlist: params.watchlist || undefined,
            },
          },
        }),
      ),
    placeholderData: keepPreviousData,
    staleTime: 60_000,
  })

export const instrumentQuery = (symbol: string) =>
  queryOptions({
    queryKey: ['instrument', symbol],
    queryFn: () => unwrap(api.GET('/api/v1/instrument', { params: { query: { symbol } } })),
    staleTime: 60_000,
  })

export const historyQuery = (symbol: string, range: Range) =>
  queryOptions({
    queryKey: ['instrument', symbol, 'history', range],
    queryFn: () =>
      unwrap(api.GET('/api/v1/instrument/history', { params: { query: { symbol, range } } })),
    placeholderData: keepPreviousData,
    staleTime: 5 * 60_000,
  })

export function useWatchlist() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ symbol, on }: { symbol: string; on: boolean }) =>
      on
        ? unwrap(api.POST('/api/v1/watchlist', { body: { symbol } }))
        : unwrap(api.DELETE('/api/v1/watchlist', { params: { query: { symbol } } })),
    onSettled: () => {
      void qc.invalidateQueries({ queryKey: ['instruments'] })
      void qc.invalidateQueries({ queryKey: ['instrument'] })
      void qc.invalidateQueries({ queryKey: ['market-page'] })
      void qc.invalidateQueries({ queryKey: ['market-overview'] })
    },
  })
}

/* ── Portfolios ──────────────────────────────────────────────────────────────────────────── */

export const portfoliosQuery = queryOptions({
  queryKey: ['portfolios'],
  queryFn: () => unwrap(api.GET('/api/v1/portfolios')),
})

export const portfolioQuery = (id: string) =>
  queryOptions({
    queryKey: ['portfolio', id],
    queryFn: () =>
      unwrap(api.GET('/api/v1/portfolios/{portfolio_id}', { params: { path: { portfolio_id: id } } })),
  })

export const riskQuery = (id: string, lookback: Lookback) =>
  queryOptions({
    queryKey: ['portfolio', id, 'risk', lookback],
    queryFn: () =>
      unwrap(
        api.GET('/api/v1/portfolios/{portfolio_id}/risk', {
          params: { path: { portfolio_id: id }, query: { lookback } },
        }),
      ),
    placeholderData: keepPreviousData,
  })

export const proposalQuery = (id: string) =>
  queryOptions({
    queryKey: ['proposal', id],
    queryFn: () =>
      unwrap(api.GET('/api/v1/proposals/{proposal_id}', { params: { path: { proposal_id: id } } })),
  })

export function useRiskPreview() {
  return useMutation({
    mutationFn: (body: { holdings: HoldingIn[]; lookback?: Lookback; notional_usd?: number | null }) =>
      unwrap(api.POST('/api/v1/risk/preview', { body: { lookback: '1Y', ...body } })),
  })
}

/** Risk check of an unsaved mix (Portfolio Studio draft). Cached per exact mix; nothing is stored. */
export const draftCheckQuery = (holdings: HoldingIn[]) =>
  queryOptions({
    queryKey: ['draft-check', holdings],
    queryFn: () => unwrap(api.POST('/api/v1/risk/preview', { body: { lookback: '1Y', holdings } })),
    staleTime: 5 * 60_000,
    placeholderData: keepPreviousData,
  })

export function useCreatePortfolio() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: { name: string; goal: string; notional_usd?: number | null; holdings: HoldingIn[] }) =>
      unwrap(api.POST('/api/v1/portfolios', { body })),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['portfolios'] }),
  })
}

export function useProposeChange(portfolioId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: { holdings: HoldingIn[]; summary?: string }) =>
      unwrap(
        api.POST('/api/v1/portfolios/{portfolio_id}/proposals', {
          params: { path: { portfolio_id: portfolioId } },
          body: { summary: 'Changes made by you.', ...body },
        }),
      ),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['portfolio', portfolioId] }),
  })
}

/** Suggested mixes for a portfolio. Nothing is saved; a chosen mix becomes a proposal. */
export function useOptimize(portfolioId: string) {
  return useMutation({
    mutationFn: (body: Partial<OptimizeIn>) =>
      unwrap(
        api.POST('/api/v1/portfolios/{portfolio_id}/optimize', {
          params: { path: { portfolio_id: portfolioId } },
          body: body as OptimizeIn,
        }),
      ).then((v): OptimizationView => {
        const out = { ...v } as Record<string, unknown>
        for (const k of OPT_LISTS) out[k] = v[k] ?? []
        return out as OptimizationView
      }),
  })
}

export function useDecideProposal() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, approve }: { id: string; approve: boolean }) =>
      unwrap(
        approve
          ? api.POST('/api/v1/proposals/{proposal_id}/approve', { params: { path: { proposal_id: id } } })
          : api.POST('/api/v1/proposals/{proposal_id}/reject', { params: { path: { proposal_id: id } } }),
      ),
    onSettled: () => {
      void qc.invalidateQueries({ queryKey: ['portfolios'] })
      void qc.invalidateQueries({ queryKey: ['portfolio'] })
      void qc.invalidateQueries({ queryKey: ['proposal'] })
    },
  })
}

export function useArchivePortfolio() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string) =>
      unwrap(api.DELETE('/api/v1/portfolios/{portfolio_id}', { params: { path: { portfolio_id: id } } })),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['portfolios'] }),
  })
}

/* ── Profile ─────────────────────────────────────────────────────────────────────────────── */

export const profileQuery = queryOptions({
  queryKey: ['profile'],
  queryFn: () => unwrap(api.GET('/api/v1/profile')),
})

export function useAssessProfile() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: { answers: Record<string, string>; save: boolean }) =>
      unwrap(api.POST('/api/v1/profile/assess', { body })),
    onSuccess: (res) => {
      if (res.saved) {
        void qc.invalidateQueries({ queryKey: ['profile'] })
        void qc.invalidateQueries({ queryKey: ['portfolio'] })
      }
    },
  })
}

/* ── Technical area ──────────────────────────────────────────────────────────────────────── */

export const tracesQuery = queryOptions({
  queryKey: ['lab', 'traces'],
  queryFn: () => unwrap(api.GET('/api/v1/lab/traces', { params: { query: { limit: 100 } } })),
})

export const traceQuery = (id: string) =>
  queryOptions({
    queryKey: ['lab', 'trace', id],
    queryFn: () => unwrap(api.GET('/api/v1/lab/traces/{trace_id}', { params: { path: { trace_id: id } } })),
  })

export const rulebaseQuery = (name: string) =>
  queryOptions({
    queryKey: ['lab', 'rulebase', name],
    queryFn: () => unwrap(api.GET('/api/v1/lab/rulebases/{name}', { params: { path: { name } } })),
    staleTime: Infinity,
  })

export const policyQuery = (name: string) =>
  queryOptions({
    queryKey: ['lab', 'policy', name],
    queryFn: () => unwrap(api.GET('/api/v1/lab/policies/{name}', { params: { path: { name } } })),
    staleTime: Infinity,
  })

export function useCspRun() {
  return useMutation({
    mutationFn: (body: CspRunIn) => unwrap(api.POST('/api/v1/lab/csp/run', { body })),
  })
}

export function useWhyNot() {
  return useMutation({
    mutationFn: (body: { trace_id: string; rule_id: string }) =>
      unwrap(api.POST('/api/v1/lab/why-not', { body })),
  })
}

/* ── Plain-language helpers ──────────────────────────────────────────────────────────────── */

export const GOALS: Array<{ value: string; label: string }> = [
  { value: 'grow', label: 'Grow my money over time' },
  { value: 'balanced', label: 'Balance growth and stability' },
  { value: 'preserve', label: 'Protect what I have' },
  { value: 'income', label: 'Earn regular income' },
]

export const SEVERITY_LABEL: Record<string, string> = {
  high: 'Important',
  medium: 'Worth a look',
  low: 'Minor',
  info: 'Note',
}

/* ── Scenarios, history and backtests ────────────────────────────────────────────────────── */

export type ShockPreset = Schemas['ShockPreset']
export type ShockView = Schemas['ShockView']
export type ShockIn = Schemas['ShockIn']
export type HistoryView = Schemas['HistoryView']
export type EpisodeView = Schemas['EpisodeView']
export type BacktestView = Schemas['BacktestView']
export type StrategyOut = Schemas['StrategyOut']

export const presetsQuery = queryOptions({
  queryKey: ['scenario-presets'],
  queryFn: () => unwrap(api.GET('/api/v1/scenarios/presets')),
  staleTime: Infinity,
})

export function useShock(portfolioId: string) {
  return useMutation({
    mutationFn: (body: Partial<ShockIn>) =>
      unwrap(
        api.POST('/api/v1/portfolios/{portfolio_id}/scenarios/shock', {
          params: { path: { portfolio_id: portfolioId } },
          body: { shocks: {}, lookback: '3Y', ...body } as ShockIn,
        }),
      ),
  })
}

export const historyEpisodesQuery = (id: string) =>
  queryOptions({
    queryKey: ['portfolio', id, 'history'],
    queryFn: () =>
      unwrap(
        api.GET('/api/v1/portfolios/{portfolio_id}/scenarios/history', { params: { path: { portfolio_id: id } } }),
      ),
  })

export type Rebalance = 'monthly' | 'quarterly' | 'never'

export const backtestQuery = (id: string, rebalance: Rebalance, costBps: number) =>
  queryOptions({
    queryKey: ['portfolio', id, 'backtest', rebalance, costBps],
    queryFn: () =>
      unwrap(
        api.POST('/api/v1/portfolios/{portfolio_id}/backtest', {
          params: { path: { portfolio_id: id } },
          body: { rebalance, cost_bps: costBps },
        }),
      ),
    placeholderData: keepPreviousData,
  })

/* ── Alerts and agent review ─────────────────────────────────────────────────────────────── */

export type AlertOut = Schemas['AlertOut']
export type ReviewView = Schemas['ReviewView']

export const alertsQuery = queryOptions({
  queryKey: ['alerts'],
  queryFn: () => unwrap(api.GET('/api/v1/alerts')),
})

export function useCheckAlerts() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => unwrap(api.POST('/api/v1/alerts/check')),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['alerts'] }),
  })
}

export function useAlertFeedback() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, feedback }: { id: string; feedback: 'useful' | 'not_useful' | 'dismiss' }) =>
      unwrap(
        api.POST('/api/v1/alerts/{alert_id}/feedback', { params: { path: { alert_id: id } }, body: { feedback } }),
      ),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['alerts'] }),
  })
}

export function useReview(portfolioId: string) {
  return useMutation({
    mutationFn: () =>
      unwrap(api.POST('/api/v1/portfolios/{portfolio_id}/review', { params: { path: { portfolio_id: portfolioId } } })),
  })
}

/* ── Advisor ─────────────────────────────────────────────────────────────────────────────── */

export type AdvisorReply = Schemas['AdvisorReply']
export type ChatMessage = Schemas['ChatMessage']

export const advisorStatusQuery = queryOptions({
  queryKey: ['advisor-status'],
  queryFn: () => unwrap(api.GET('/api/v1/advisor/status')),
})

export function useAdvisorChat() {
  return useMutation({
    mutationFn: (body: { messages: ChatMessage[]; portfolio_id?: string | null; conversation_id?: string | null }) =>
      unwrap(api.POST('/api/v1/advisor/chat', { body: { portfolio_id: null, ...body } })),
  })
}

export interface AdvisorProgress {
  tool: string
  label: string
  state: 'start' | 'done' | 'error'
}
export type AdvisorEvent =
  | { event: 'ack'; data: { conversation_id: string } }
  | { event: 'progress'; data: AdvisorProgress }
  | { event: 'final'; data: AdvisorReply }
  | { event: 'cancelled'; data: Record<string, never> }
  | { event: 'error'; data: { message: string } }

/**
 * One advisor turn as server-sent events. Progress events are real (sent when an engine starts or
 * finishes); answer text arrives only in `final`, after the server has verified it. Aborting the
 * signal closes the stream, which cancels the turn on the server (nothing is saved).
 */
export class AdvisorStreamError extends Error {
  readonly status: number
  readonly detail: string | undefined
  constructor(status: number, detail?: string) {
    super(detail || `advisor stream ${status}`)
    this.status = status
    this.detail = detail
  }
}

export async function streamAdvisor(
  body: { messages: ChatMessage[]; portfolio_id?: string | null; conversation_id?: string | null },
  onEvent: (e: AdvisorEvent) => void,
  signal: AbortSignal,
): Promise<void> {
  const res = await fetch('/api/v1/advisor/chat/stream', {
    method: 'POST',
    credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream', ...csrfHeaders() },
    body: JSON.stringify({ portfolio_id: null, ...body }),
    signal,
  })
  if (!res.ok || !res.body) {
    // A refusal (e.g. 429 from the usage guard) carries a plain-language problem detail.
    const problem = (await res.json().catch(() => null)) as { detail?: string } | null
    throw new AdvisorStreamError(res.status, problem?.detail)
  }
  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader()
  let buf = ''
  for (;;) {
    const { value, done } = await reader.read()
    if (done) break
    buf += value
    let cut: number
    // Normalise CRLF so event boundaries are always a blank line ("\n\n").
    buf = buf.replaceAll('\r\n', '\n')
    while ((cut = buf.indexOf('\n\n')) >= 0) {
      const chunk = buf.slice(0, cut)
      buf = buf.slice(cut + 2)
      let event = 'message'
      let data = ''
      for (const line of chunk.split('\n')) {
        if (line.startsWith('event: ')) event = line.slice(7)
        else if (line.startsWith('data: ')) data += line.slice(6)
      }
      if (data) onEvent({ event, data: JSON.parse(data) } as AdvisorEvent)
    }
  }
}

export function forgetAdvisorConversation(conversationId: string) {
  return unwrap(
    api.DELETE('/api/v1/advisor/conversations/{conversation_id}', { params: { path: { conversation_id: conversationId } } }),
  )
}

/* ── Intelligence Lab: agents and monitoring ─────────────────────────────────────────────── */

export const labAgentsQuery = queryOptions({
  queryKey: ['lab', 'agents'],
  queryFn: () => unwrap(api.GET('/api/v1/lab/agents')),
})

export const labMonitoringQuery = queryOptions({
  queryKey: ['lab', 'monitoring'],
  queryFn: () => unwrap(api.GET('/api/v1/lab/monitoring')),
})

export function useRunMonitoring() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => unwrap(api.POST('/api/v1/lab/monitoring/run')),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['lab', 'monitoring'] }),
  })
}

export const labEvaluationQuery = queryOptions({
  queryKey: ['lab', 'evaluation'],
  queryFn: () => unwrap(api.GET('/api/v1/lab/evaluation')),
})
