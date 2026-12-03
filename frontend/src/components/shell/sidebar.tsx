import { useQuery } from '@tanstack/react-query'
import { Link, useRouterState } from '@tanstack/react-router'
import { PanelLeftClose, PanelLeftOpen } from 'lucide-react'
import { QuantaraMark } from '@/components/brand/mark'
import { Tooltip } from '@/components/ui/primitives'
import { cn } from '@/lib/cn'
import { profileQuery } from '@/lib/domain'
import { sessionQuery } from '@/lib/queries'
import { SETTINGS_NAV, isActivePath, useNav, type NavItem } from './nav'

function NavLink({ item, collapsed }: { item: NavItem; collapsed: boolean }) {
  const pathname = useRouterState({ select: (s) => s.location.pathname })
  const active = isActivePath(pathname, item.to)
  const link = (
    <Link
      to={item.to}
      aria-current={active ? 'page' : undefined}
      aria-label={collapsed ? item.label : undefined}
      className={cn(
        'flex h-10 items-center gap-3 rounded-[9px] px-3 text-[0.9375rem] transition-colors duration-150',
        active
          ? 'bg-surface font-semibold text-accent shadow-[0_1px_0_rgb(18_26_51/0.06)]'
          : 'text-fg-muted hover:bg-surface/60 hover:text-fg',
        collapsed && 'justify-center px-0',
      )}
    >
      <item.icon aria-hidden className="size-[18px] shrink-0" strokeWidth={1.6} />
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
  return (
    <Link
      to="/profile"
      className={cn('flex items-center gap-3 rounded-[9px] py-2', collapsed ? 'justify-center' : 'px-1.5')}
      title="Investor profile"
    >
      <span className="flex size-9 shrink-0 items-center justify-center rounded-full bg-accent font-display text-[1.2rem] text-accent-fg">
        {name[0]?.toUpperCase()}
      </span>
      {!collapsed ? (
        <span className="min-w-0 leading-tight">
          <span className="block truncate text-body-sm font-semibold text-fg">{name}</span>
          <span className="block truncate text-caption text-fg-subtle">
            {label ? `${label} profile` : 'Profile not set yet'}
          </span>
        </span>
      ) : null}
    </Link>
  )
}

export function Sidebar({ collapsed, onToggle }: { collapsed: boolean; onToggle: () => void }) {
  const nav = useNav()
  return (
    <aside
      className={cn(
        'sticky top-0 hidden h-dvh shrink-0 flex-col border-r border-line bg-surface-2/80 backdrop-blur-[2px] md:flex',
        collapsed ? 'w-[72px]' : 'w-60',
        'transition-[width] duration-150 ease-out',
      )}
      aria-label="Primary"
    >
      <div className={cn('flex h-[72px] items-center', collapsed ? 'justify-center' : 'px-5')}>
        <Link to="/" className="flex items-center gap-3 rounded-md" aria-label="Quantara home">
          <QuantaraMark className="size-7" />
          {!collapsed ? <span className="font-display text-[1.6rem] leading-none text-fg">Quantara</span> : null}
        </Link>
      </div>
      <nav className="flex flex-1 flex-col gap-7 overflow-y-auto px-3 pt-4 pb-4">
        <ul className="space-y-1">
          {nav.investor.map((item) => (
            <li key={item.to}>
              <NavLink item={item} collapsed={collapsed} />
            </li>
          ))}
        </ul>
        {nav.lab.length > 0 ? (
          <div>
            {!collapsed ? (
              <p className="eyebrow mb-2 px-3">Intelligence Lab</p>
            ) : (
              <div aria-hidden className="mx-auto mb-3 h-px w-6 bg-rule" />
            )}
            <ul className="space-y-0.5" aria-label="Intelligence Lab">
              {nav.lab.map((item) => (
                <li key={item.to}>
                  <NavLink item={item} collapsed={collapsed} />
                </li>
              ))}
            </ul>
          </div>
        ) : null}
      </nav>
      <div className="space-y-1 border-t border-line px-3 py-3">
        <NavLink item={SETTINGS_NAV} collapsed={collapsed} />
        <button
          type="button"
          onClick={onToggle}
          className={cn(
            'hidden h-9 w-full items-center gap-3 rounded-[9px] px-3 text-body-sm text-fg-muted hover:bg-surface/60 hover:text-fg xl:flex',
            collapsed && 'justify-center px-0',
          )}
          aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          aria-expanded={!collapsed}
        >
          {collapsed ? (
            <PanelLeftOpen aria-hidden className="size-[18px]" strokeWidth={1.6} />
          ) : (
            <PanelLeftClose aria-hidden className="size-[18px]" strokeWidth={1.6} />
          )}
          {!collapsed ? <span>Collapse</span> : null}
        </button>
        <div className="border-t border-line pt-2">
          <Who collapsed={collapsed} />
        </div>
      </div>
    </aside>
  )
}
