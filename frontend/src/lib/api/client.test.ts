import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApiError, api, setCsrfToken, unwrap } from './client'

function respond(status: number, body: unknown, contentType = 'application/json') {
  return vi.fn(async () => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': contentType } }))
}

afterEach(() => {
  vi.unstubAllGlobals()
  setCsrfToken(null)
})

describe('API client', () => {
  it('turns problem+json into a typed ApiError with the trace id', async () => {
    vi.stubGlobal(
      'fetch',
      respond(
        401,
        { title: 'Unauthenticated', status: 401, code: 'GOV_UNAUTHENTICATED', detail: 'Sign in to continue.', trace_id: 'abc123' },
        'application/problem+json',
      ),
    )
    const err = await unwrap(api.GET('/api/v1/auth/me')).catch((e: unknown) => e)
    expect(err).toBeInstanceOf(ApiError)
    expect(err).toMatchObject({ status: 401, code: 'GOV_UNAUTHENTICATED', traceId: 'abc123', message: 'Sign in to continue.' })
  })

  it('reports an unreachable server distinctly', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => Promise.reject(new TypeError('Failed to fetch'))))
    const err = await unwrap(api.GET('/api/v1/system/info')).catch((e: unknown) => e)
    expect(err).toMatchObject({ status: 0, code: 'NETWORK_UNREACHABLE' })
  })

  it('sends the CSRF token on mutations only', async () => {
    const fetchMock = vi.fn(async (_req: Request) => new Response(null, { status: 204 }))
    vi.stubGlobal('fetch', fetchMock)
    setCsrfToken('csrf-token-value')
    await api.POST('/api/v1/auth/logout')
    await api.GET('/api/v1/system/info')
    const [post, get] = fetchMock.mock.calls.map((c) => c[0])
    expect(post?.headers.get('X-CSRF-Token')).toBe('csrf-token-value')
    expect(get?.headers.get('X-CSRF-Token')).toBeNull()
  })
})
