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
      className="fixed inset-x-0 bottom-0 z-30 border-t border-line/70 bg-surface/90 pb-[env(safe-area-inset-bottom)] backdrop-blur-xl backdrop-saturate-150 md:hidden [body:has(#advisor-input:focus)_&]:hidden"
    >
      <ul className="mx-auto grid max-w-lg grid-cols-5 px-1">
        {INVESTOR_NAV.map((item) => {
          const active = isActivePath(pathname, item.to)
          return (
            <li key={item.to}>
              <Link
                to={item.to}
                aria-current={active ? 'page' : undefined}
                className={cn(
                  'group flex h-[58px] flex-col items-center justify-center gap-1 text-[0.6875rem] font-medium tracking-[0.01em] transition-colors',
                  active ? 'text-accent' : 'text-fg-subtle',
                )}
              >
                <span
                  className={cn(
                    'flex h-7 w-12 items-center justify-center rounded-full transition-[background-color,transform] duration-200 group-active:scale-90',
                    active && 'bg-accent-weak',
                  )}
                >
                  <item.icon aria-hidden filled={active} className="size-[21px] [--knock:var(--accent-weak)]" />
                </span>
                {item.label}
              </Link>
            </li>
          )
        })}
      </ul>
    </nav>
  )
}
