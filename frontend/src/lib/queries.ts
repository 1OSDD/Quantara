import { queryOptions, useMutation, useQueryClient } from '@tanstack/react-query'
import { ApiError, api, setCsrfToken, unwrap, type Schemas } from './api/client'

export type Session = Schemas['SessionOut']
export type Role = Session['user']['roles'][number]

export const sessionQuery = queryOptions({
  queryKey: ['session'],
  queryFn: async (): Promise<Session | null> => {
    try {
      const session = await unwrap(api.GET('/api/v1/auth/me'))
      setCsrfToken(session.csrf_token)
      return session
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        setCsrfToken(null)
        return null
      }
      throw err
    }
  },
  staleTime: 60_000,
  retry: false,
})

export const systemInfoQuery = queryOptions({
  queryKey: ['system', 'info'],
  queryFn: () => unwrap(api.GET('/api/v1/system/info')),
  staleTime: Infinity,
})

export const readinessQuery = queryOptions({
  queryKey: ['system', 'ready'],
  // /readyz answers 503 with the same body when not ready; surface the body either way.
  queryFn: async () => {
    const res = await fetch('/readyz', { credentials: 'same-origin' })
    return (await res.json()) as Schemas['ReadyOut']
  },
  refetchInterval: 30_000,
})

export const marketStatusQuery = queryOptions({
  queryKey: ['market', 'status'],
  queryFn: () => unwrap(api.GET('/api/v1/market/status')),
  refetchInterval: 30_000,
})

export const dataSourcesQuery = queryOptions({
  queryKey: ['data-sources'],
  queryFn: () => unwrap(api.GET('/api/v1/data-sources')),
  staleTime: 5 * 60_000,
})

export const dataCoverageQuery = queryOptions({
  queryKey: ['data-sources', 'coverage'],
  queryFn: () => unwrap(api.GET('/api/v1/data-sources/coverage')),
  staleTime: 60_000,
})

export const chainVerifyQuery = queryOptions({
  queryKey: ['governance', 'chain'],
  queryFn: () => unwrap(api.GET('/api/v1/governance/chain/verify')),
  staleTime: 0,
})

export const decisionRecordsQuery = (limit = 50) =>
  queryOptions({
    queryKey: ['governance', 'records', limit],
    queryFn: () => unwrap(api.GET('/api/v1/governance/decision-records', { params: { query: { limit } } })),
  })

export const auditQuery = (limit = 50) =>
  queryOptions({
    queryKey: ['governance', 'audit', limit],
    queryFn: () => unwrap(api.GET('/api/v1/governance/audit', { params: { query: { limit } } })),
  })

export function useLogin() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: { email: string; password: string }) =>
      unwrap(api.POST('/api/v1/auth/login', { body })),
    onSuccess: (session) => {
      setCsrfToken(session.csrf_token)
      qc.setQueryData(sessionQuery.queryKey, session)
    },
  })
}

export function useLogout() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => unwrap(api.POST('/api/v1/auth/logout')),
    onSuccess: () => {
      setCsrfToken(null)
      qc.clear()
      qc.setQueryData(sessionQuery.queryKey, null)
      // A full load of the sign-in page drops every in-memory query, timer and request of the
      // signed-in app, so nothing from the old session can render afterwards.
      window.location.replace('/login')
    },
  })
}

export function hasAnyRole(session: Session | null | undefined, roles: Role[]): boolean {
  return !!session && session.user.roles.some((r) => roles.includes(r))
}
