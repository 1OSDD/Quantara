import { Link, useRouterState } from '@tanstack/react-router'
import { cn } from '@/lib/cn'
import { INVESTOR_NAV, isActivePath } from './nav'

/** Native-style tab bar below 768px: the five investor destinations (UI_UX_SPEC §3, §11).
 * Settings, and the Intelligence Lab for staff accounts, are in the account menu at the top.
 * It hides while the advisor composer has focus, so the keyboard has the full height. */
export function MobileNav() {
  const pathname = useRouterState({ select: (s) => s.location.pathname })
  return (
    <nav
      aria-label="Primary"
      className="fixed inset-x-0 bottom-0 z-30 border-t border-line bg-surface/95 pb-[env(safe-area-inset-bottom)] backdrop-blur-md md:hidden [body:has(#advisor-input:focus)_&]:hidden"
    >
      <ul className="grid grid-cols-5">
        {INVESTOR_NAV.map((item) => {
          const active = isActivePath(pathname, item.to)
          return (
            <li key={item.to}>
              <Link
                to={item.to}
                aria-current={active ? 'page' : undefined}
                className={cn(
                  'relative flex h-14 flex-col items-center justify-center gap-0.5 text-[0.6875rem] font-medium transition-colors',
                  active ? 'text-accent' : 'text-fg-muted active:text-fg',
                )}
              >
                {active ? <span aria-hidden className="absolute top-0 h-0.5 w-8 rounded-full bg-accent" /> : null}
                <item.icon aria-hidden className="size-[22px]" strokeWidth={active ? 1.9 : 1.6} />
                {item.label}
              </Link>
            </li>
          )
        })}
      </ul>
    </nav>
  )
}
