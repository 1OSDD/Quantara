import { useQuery } from '@tanstack/react-query'
import { Link, useRouterState } from '@tanstack/react-router'
import { CollapseIcon, ExpandIcon } from '@/components/brand/nav-icons'
import { QuantaraMark } from '@/components/brand/mark'
import { Tooltip } from '@/components/ui/primitives'
import { cn } from '@/lib/cn'
import { profileQuery } from '@/lib/domain'
import { sessionQuery } from '@/lib/queries'
import { SETTINGS_NAV, isActivePath, useNav, type NavItem } from './nav'

/* The rail is part of the navy frame that holds the page "sheet" (ADR-040). Active destinations
 * get the filled icon, a brass bearing mark on the rail edge and the full-strength label. */

function RailLink({ item, collapsed }: { item: NavItem; collapsed: boolean }) {
  const pathname = useRouterState({ select: (s) => s.location.pathname })
  const active = isActivePath(pathname, item.to)
  const link = (
    <Link
      to={item.to}
      aria-current={active ? 'page' : undefined}
      aria-label={collapsed ? item.label : undefined}
      className={cn(
        'group relative flex h-10 items-center gap-3 rounded-[10px] text-[0.9375rem] transition-[background-color,color] duration-150',
        collapsed ? 'mx-auto w-11 justify-center' : 'px-3',
        active ? 'bg-frame-2 font-medium text-frame-fg' : 'text-frame-muted hover:bg-frame-2/60 hover:text-frame-fg',
      )}
    >
      <span
        aria-hidden
        className={cn(
          'absolute top-1/2 h-5 w-[3px] -translate-y-1/2 rounded-full bg-white transition-[opacity,transform] duration-200',
          collapsed ? '-left-[14px]' : '-left-3',
          active ? 'opacity-100' : 'scale-y-0 opacity-0',
        )}
      />
      <item.icon
        aria-hidden
        filled={active}
        className={cn(
          'size-[21px] shrink-0 transition-[transform,color] duration-150 group-hover:-translate-y-px group-active:translate-y-0 group-active:scale-90 [--knock:var(--frame-2)]',
          active && 'text-white',
        )}
      />
      {!collapsed ? <span className="truncate">{item.label}</span> : null}
    </Link>
  )
  if (!collapsed) return link
  return (
    <Tooltip side="right" content={item.label}>
      {link}
    </Tooltip>
  )
}

function Who({ collapsed }: { collapsed: boolean }) {
  const { data: session } = useQuery(sessionQuery)
  const { data: profile } = useQuery({ ...profileQuery, enabled: !!session })
  if (!session) return null
  const name = session.user.display_name || session.user.email.split('@')[0] || 'You'
  const label = profile?.profile_label
  const body = (
    <Link
      to="/profile"
      className={cn(
        'flex items-center gap-3 rounded-[10px] py-2 text-frame-fg hover:bg-frame-2/60',
        collapsed ? 'mx-auto w-11 justify-center' : 'px-2',
      )}
      aria-label={collapsed ? `${name}, investor profile` : undefined}
    >
      <span className="flex size-8 shrink-0 items-center justify-center rounded-full border border-frame-muted/40 font-display text-[1.15rem] text-frame-fg">
        {name[0]?.toUpperCase()}
      </span>
      {!collapsed ? (
        <span className="min-w-0 leading-tight">
          <span className="block truncate text-body-sm font-medium">{name}</span>
          <span className="block truncate text-caption text-frame-muted">
            {label ? `${label} investor` : 'Profile not set'}
          </span>
        </span>
      ) : null}
    </Link>
  )
  return collapsed ? (
    <Tooltip side="right" content={name}>
      {body}
    </Tooltip>
  ) : (
    body
  )
}

export function Sidebar({ collapsed, onToggle }: { collapsed: boolean; onToggle: () => void }) {
  const nav = useNav()
  return (
    <aside
      className={cn(
        'hidden h-dvh shrink-0 flex-col bg-frame text-frame-fg md:row-span-2 md:flex',
        collapsed ? 'w-[76px]' : 'w-[232px]',
        'transition-[width] duration-200 ease-[var(--ease-out)]',
      )}
      aria-label="Primary"
    >
      <div className={cn('flex h-[60px] shrink-0 items-center', collapsed ? 'justify-center' : 'px-5')}>
        <Link to="/" className="flex items-center gap-2.5 rounded-md" aria-label="Quantara home">
          <QuantaraMark className="size-7 text-white" title="" />
          {!collapsed ? <span className="font-display text-[1.55rem] leading-none text-frame-fg">Quantara</span> : null}
        </Link>
      </div>
      <nav className={cn('flex flex-1 flex-col gap-6 overflow-y-auto pt-5 pb-4', collapsed ? 'px-0' : 'px-3')}>
        <ul className="space-y-1">
          {nav.investor.map((item) => (
            <li key={item.to}>
              <RailLink item={item} collapsed={collapsed} />
            </li>
          ))}
        </ul>
        {nav.lab.length > 0 ? (
          <div>
            {!collapsed ? (
              <p className="mb-2 px-3 font-display text-[1.05rem] text-frame-muted italic">Intelligence Lab</p>
            ) : (
              <div aria-hidden className="mx-auto mb-3 h-px w-6 bg-frame-muted/30" />
            )}
            <ul className="space-y-0.5" aria-label="Intelligence Lab">
              {nav.lab.map((item) => (
                <li key={item.to}>
                  <RailLink item={item} collapsed={collapsed} />
                </li>
              ))}
            </ul>
          </div>
        ) : null}
      </nav>
      <div className={cn('space-y-1 py-3', collapsed ? 'px-0' : 'px-3')}>
        <RailLink item={SETTINGS_NAV} collapsed={collapsed} />
        <button
          type="button"
          onClick={onToggle}
          className={cn(
            'hidden h-10 items-center gap-3 rounded-[10px] text-body-sm text-frame-muted hover:bg-frame-2/60 hover:text-frame-fg xl:flex',
            collapsed ? 'mx-auto w-11 justify-center' : 'w-full px-3',
          )}
          aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          aria-expanded={!collapsed}
        >
          {collapsed ? (
            <ExpandIcon aria-hidden className="size-[20px]" />
          ) : (
            <CollapseIcon aria-hidden className="size-[20px]" />
          )}
          {!collapsed ? <span>Collapse</span> : null}
        </button>
        <div className="mt-2 border-t border-frame-muted/15 pt-3">
          <Who collapsed={collapsed} />
        </div>
      </div>
    </aside>
  )
}
