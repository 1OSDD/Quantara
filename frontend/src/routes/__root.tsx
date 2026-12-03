import type { QueryClient } from '@tanstack/react-query'
import { Link, Outlet, createRootRouteWithContext } from '@tanstack/react-router'
import { Compass } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { TooltipProvider } from '@/components/ui/primitives'
import { EmptyState, ErrorState } from '@/components/states/states'

export const Route = createRootRouteWithContext<{ queryClient: QueryClient }>()({
  component: () => (
    <TooltipProvider delayDuration={250} skipDelayDuration={100}>
      <Outlet />
    </TooltipProvider>
  ),
  notFoundComponent: () => (
    <div className="mx-auto max-w-lg py-16">
      <EmptyState
        icon={Compass}
        title="Page not found"
        action={
          <Button asChild variant="primary">
            <Link to="/">Go home</Link>
          </Button>
        }
      >
        There is no page at this address.
      </EmptyState>
    </div>
  ),
  errorComponent: ({ error, reset }) => (
    <div className="mx-auto max-w-xl px-4 py-16">
      <ErrorState error={error} title="Quantara could not load this page" onRetry={reset} />
    </div>
  ),
})
