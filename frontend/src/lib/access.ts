import { redirect } from '@tanstack/react-router'
import type { QueryClient } from '@tanstack/react-query'
import { hasAnyRole, sessionQuery, type Role, type Session } from './queries'

/** Roles that may open the technical area (traces, rule bases, governance, data operations). */
export const LAB_ROLES: Role[] = ['knowledge_engineer', 'auditor', 'admin']

export function isLabUser(session: Session | null | undefined): boolean {
  return hasAnyRole(session, LAB_ROLES)
}

/** Route guard: investors are sent home; the server enforces the same rule on every endpoint. */
export async function requireLab({ context }: { context: { queryClient: QueryClient } }) {
  const session = await context.queryClient.ensureQueryData(sessionQuery)
  if (!isLabUser(session)) throw redirect({ to: '/' })
}
