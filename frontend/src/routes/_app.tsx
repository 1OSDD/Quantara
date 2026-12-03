import { createFileRoute, redirect } from '@tanstack/react-router'
import { AppShell } from '@/components/shell/app-shell'
import { accountQuery } from '@/lib/account'
import { sessionQuery } from '@/lib/queries'

/** Authenticated layout. Anonymous visitors see the welcome page at "/", and are sent to sign in
 * (with a return path) for any deeper link. An investor who started onboarding and left before
 * finishing goes back to it; accounts that never started it are not interrupted. */
export const Route = createFileRoute('/_app')({
  beforeLoad: async ({ context, location }) => {
    const session = await context.queryClient.ensureQueryData(sessionQuery)
    if (!session) {
      if (location.pathname === '/') throw redirect({ to: '/welcome' })
      throw redirect({ to: '/login', search: { redirect: location.href } })
    }
    const account = await context.queryClient.ensureQueryData(accountQuery).catch(() => null)
    const ob = account?.onboarding
    if (ob && !ob.completed_at && ob.step !== 'welcome') throw redirect({ to: '/onboarding' })
    return { session }
  },
  component: AppLayout,
})

function AppLayout() {
  const { session } = Route.useRouteContext()
  return <AppShell session={session} />
}
