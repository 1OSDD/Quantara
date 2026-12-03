import { queryOptions, useMutation, useQueryClient } from '@tanstack/react-query'
import { api, setCsrfToken, unwrap, type Schemas } from './api/client'
import { sessionQuery } from './queries'

export type AccountSettings = Schemas['AccountSettings']
export type Onboarding = Schemas['Onboarding']
export type Preferences = Schemas['Preferences']
export type ConversationSummary = Schemas['ConversationSummary']

/** Public: whether sign-up is open, needs a class code, and whether reset e-mails are sent. */
export const registrationQuery = queryOptions({
  queryKey: ['auth', 'registration'],
  queryFn: () => unwrap(api.GET('/api/v1/auth/registration')),
  staleTime: 5 * 60_000,
})

/** Server-side account settings (onboarding progress, goal, theme). Never in localStorage. */
export const accountQuery = queryOptions({
  queryKey: ['account', 'settings'],
  queryFn: () => unwrap(api.GET('/api/v1/account/settings')),
  staleTime: 60_000,
})

export const conversationsQuery = queryOptions({
  queryKey: ['account', 'conversations'],
  queryFn: () => unwrap(api.GET('/api/v1/account/conversations')),
  staleTime: 30_000,
})

export function useRegister() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: { email: string; password: string; display_name: string; code: string }) =>
      unwrap(api.POST('/api/v1/auth/register', { body })),
    onSuccess: (session) => {
      setCsrfToken(session.csrf_token)
      qc.setQueryData(sessionQuery.queryKey, session)
    },
  })
}

export function useRequestReset() {
  return useMutation({
    mutationFn: (email: string) => unwrap(api.POST('/api/v1/auth/password-reset', { body: { email } })),
  })
}

export function useConfirmReset() {
  return useMutation({
    mutationFn: (body: { token: string; new_password: string }) =>
      unwrap(api.POST('/api/v1/auth/password-reset/confirm', { body })),
  })
}

export function useChangePassword() {
  return useMutation({
    mutationFn: (body: { current_password: string; new_password: string }) =>
      unwrap(api.POST('/api/v1/auth/password', { body })),
  })
}

export function useSaveOnboarding() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: Onboarding) => unwrap(api.PUT('/api/v1/account/onboarding', { body })),
    onSuccess: (s) => qc.setQueryData(accountQuery.queryKey, s),
  })
}

export function useSavePreferences() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: Preferences) => unwrap(api.PUT('/api/v1/account/preferences', { body })),
    onSuccess: (s) => qc.setQueryData(accountQuery.queryKey, s),
  })
}

export const MIN_PASSWORD = 12

/** Same-origin, path-absolute targets only; never "//host" or absolute URLs. */
export function safeRedirect(target: string | undefined): string {
  return target && target.startsWith('/') && !target.startsWith('//') ? target : '/'
}
