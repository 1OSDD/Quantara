import createClient, { type Middleware } from 'openapi-fetch'
import type { components, paths } from './schema'

export type Schemas = components['schemas']

/**
 * RFC 9457 problem details as emitted by the backend (`api/errors.py`).
 * `code` is a Quantara domain code such as `GOV_UNAUTHENTICATED` or `DATA_BASIS_INCOMPATIBLE`.
 */
export interface Problem {
  type?: string
  title: string
  status: number
  detail?: string
  code: string
  trace_id?: string
  [key: string]: unknown
}

export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly traceId: string | undefined
  readonly problem: Problem

  constructor(problem: Problem) {
    super(problem.detail || problem.title)
    this.name = 'ApiError'
    this.status = problem.status
    this.code = problem.code
    this.traceId = problem.trace_id
    this.problem = problem
  }
}

const SAFE_METHODS = new Set(['GET', 'HEAD', 'OPTIONS'])
let csrfToken: string | null = null

/** The CSRF token is held in memory only; `/auth/me` re-issues it after a reload. */
export function setCsrfToken(token: string | null): void {
  csrfToken = token
}

/** Headers for a mutating request made outside openapi-fetch (e.g. a streamed response). */
export function csrfHeaders(): Record<string, string> {
  return csrfToken ? { 'X-CSRF-Token': csrfToken } : {}
}

const csrfMiddleware: Middleware = {
  onRequest({ request }) {
    if (!SAFE_METHODS.has(request.method) && csrfToken) {
      request.headers.set('X-CSRF-Token', csrfToken)
    }
    return request
  },
}

export const api = createClient<paths>({
  baseUrl: typeof window === 'undefined' ? 'http://localhost' : window.location.origin,
  credentials: 'same-origin',
  // Late-bound so tests (and any instrumentation) can replace globalThis.fetch.
  fetch: (request: Request) => globalThis.fetch(request),
})
api.use(csrfMiddleware)

function toProblem(error: unknown, response: Response): Problem {
  if (error && typeof error === 'object' && 'code' in error) return error as Problem
  return {
    title: response.statusText || 'Request failed',
    status: response.status,
    code: response.status >= 500 ? 'INTERNAL' : `HTTP_${response.status}`,
    trace_id: response.headers.get('X-Trace-Id') ?? undefined,
  }
}

/** Resolve an openapi-fetch result to its data or throw a typed `ApiError`. */
export async function unwrap<T>(
  call: Promise<{ data?: T; error?: unknown; response: Response }>,
): Promise<T> {
  let result: { data?: T; error?: unknown; response: Response }
  try {
    result = await call
  } catch (cause) {
    throw new ApiError({
      title: 'Cannot reach the Quantara server',
      status: 0,
      code: 'NETWORK_UNREACHABLE',
      detail: cause instanceof Error ? cause.message : String(cause),
    })
  }
  const { data, error, response } = result
  if (!response.ok) throw new ApiError(toProblem(error, response))
  return data as T
}
