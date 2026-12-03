import * as DropdownMenu from '@radix-ui/react-dropdown-menu'
import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { ChevronDown, LogOut } from 'lucide-react'
import { SearchIcon, SettingsIcon } from '@/components/brand/nav-icons'
import { QuantaraMark } from '@/components/brand/mark'
import { Dot, Tooltip } from '@/components/ui/primitives'
import { isLabUser } from '@/lib/access'
import { cn } from '@/lib/cn'
import { formatEt } from '@/lib/format'
import { marketStatusQuery, useLogout, type Session } from '@/lib/queries'
import { LAB_NAV } from './nav'

const REASON_LABEL: Record<string, string> = {
  weekend: 'Weekend',
  holiday: 'Holiday',
  pre_open: 'Pre-market',
  after_close: 'After hours',
  session: 'Open',
}

/** Shows only open or closed; the schedule stays in the tooltip and the exchange-calendar logic. */
export function MarketStatusPill({ onFrame = false }: { compact?: boolean; onFrame?: boolean }) {
  const { data, isError } = useQuery(marketStatusQuery)
  if (isError) {
    return (
      <span className={cn('inline-flex h-8 items-center gap-2 text-dense', onFrame ? 'text-frame-muted' : 'rounded-full border border-line px-3 text-fg-muted')}>
        <Dot tone="neutral" /> Market clock unavailable
      </span>
    )
  }
  if (!data) return <span className={cn('h-8 w-44 animate-pulse rounded-full', onFrame ? 'bg-frame-2' : 'bg-surface-2')} aria-hidden />
  const open = data.state === 'open'
  const short = open ? 'US market open' : 'US market closed'
  return (
    <Tooltip
      side="bottom"
      content={
        <div className="space-y-1">
          <p className="font-medium">{open ? 'Trading is open' : `Closed · ${REASON_LABEL[data.reason] ?? 'outside trading hours'}`}</p>
          <p className="text-fg-muted">
            Now {formatEt(data.now_et, { weekday: true })} New York time, based on the New York Stock Exchange
            trading calendar.
          </p>
        </div>
      }
    >
      <button
        type="button"
        aria-label={short}
        className={cn(
          'inline-flex h-8 items-center gap-2 text-dense',
          onFrame
            ? 'rounded-md px-2 text-frame-muted hover:text-frame-fg'
            : 'rounded-full border border-line bg-surface px-3 text-fg hover:bg-surface-2',
        )}
      >
        <span
          aria-hidden
          className={cn('size-1.5 rounded-full', open ? 'bg-positive' : onFrame ? 'bg-frame-muted' : 'bg-fg-subtle')}
        />
        <span className={cn(onFrame && 'text-frame-fg')}>{short}</span>
      </button>
    </Tooltip>
  )
}

const menuItem =
  'flex h-8 cursor-pointer select-none items-center gap-2 rounded-md px-2 text-body-sm text-fg outline-none data-[highlighted]:bg-surface-2 [&_svg]:size-4 [&_svg]:text-fg-muted'

function UserMenu({ session }: { session: Session }) {
  const logout = useLogout()
  const initials =
    session.user.display_name
      .split(/\s+/)
      .map((p) => p[0])
      .join('')
      .slice(0, 2)
      .toUpperCase() || session.user.email[0]?.toUpperCase()
  return (
    <DropdownMenu.Root>
      <DropdownMenu.Trigger asChild>
        <button
          type="button"
          className="flex h-9 items-center gap-1.5 rounded-full pr-1.5 pl-0.5 text-frame-muted hover:bg-frame-2 hover:text-frame-fg"
        >
          <span className="flex size-8 items-center justify-center rounded-full bg-frame-2 text-caption font-semibold text-frame-fg ring-1 ring-frame-muted/25">
            {initials}
          </span>
          <ChevronDown aria-hidden className="size-3.5" />
          <span className="sr-only">Account menu</span>
        </button>
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content
          align="end"
          sideOffset={8}
          className="z-50 max-h-[calc(100dvh-5rem)] w-64 overflow-y-auto rounded-[var(--radius-panel)] border border-line bg-surface p-1.5 shadow-[var(--shadow-overlay)]"
        >
          <div className="flex items-start gap-3 px-2 pt-2 pb-2.5">
            <span aria-hidden className="flex size-9 shrink-0 items-center justify-center rounded-full bg-frame font-display text-[1.05rem] text-white">
              {initials}
            </span>
            <div className="min-w-0">
            <p className="truncate text-body-sm font-medium text-fg">{session.user.display_name || 'Signed in'}</p>
            <p className="truncate text-dense text-fg-muted">{session.user.email}</p>
            {isLabUser(session) ? (
            <p className="mt-1.5 flex flex-wrap gap-1">
              {session.user.roles.map((r) => (
                <span key={r} className="rounded bg-surface-2 px-1.5 py-px text-caption text-fg-muted">
                  {r.replace('_', ' ')}
                </span>
              ))}
            </p>
            ) : null}
            </div>
          </div>
          <DropdownMenu.Separator className="my-1 h-px bg-line" />
          <DropdownMenu.Item asChild className={menuItem}>
            <Link to="/settings">
              <SettingsIcon aria-hidden /> Settings
            </Link>
          </DropdownMenu.Item>
          {isLabUser(session) ? (
            <DropdownMenu.Group className="md:hidden">
              <DropdownMenu.Separator className="my-1 h-px bg-line" />
              <DropdownMenu.Label className="px-2 py-1 text-caption text-fg-muted">Intelligence Lab</DropdownMenu.Label>
              {LAB_NAV.map((item) => (
                <DropdownMenu.Item key={item.to} asChild className={menuItem}>
                  <Link to={item.to}>
                    <item.icon aria-hidden /> {item.label}
                  </Link>
                </DropdownMenu.Item>
              ))}
            </DropdownMenu.Group>
          ) : null}
          <DropdownMenu.Separator className="my-1 h-px bg-line" />
          <DropdownMenu.Item
            className={menuItem}
            onSelect={() => logout.mutate(undefined, { onError: () => window.alert('Sign-out did not complete. Please try again.') })}
          >
            <LogOut aria-hidden /> Sign out
          </DropdownMenu.Item>
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  )
}

export function TopBar({ session, onOpenPalette }: { session: Session; onOpenPalette: () => void }) {
  const isMac = typeof navigator !== 'undefined' && /Mac|iPhone|iPad/.test(navigator.platform)
  return (
    <header className="sticky top-0 z-30 flex h-[60px] shrink-0 items-center gap-3 bg-frame px-3 pt-[env(safe-area-inset-top)] text-frame-fg [box-sizing:content-box] sm:px-5 md:static md:pt-0 md:pr-6 md:pl-3 md:[box-sizing:border-box]">
      <Link to="/" className="flex items-center gap-2 md:hidden" aria-label="Quantara home">
        <QuantaraMark className="size-7 text-white" title="" />
        <span className="font-display text-[1.4rem] leading-none text-frame-fg">Quantara</span>
      </Link>
      <button
        type="button"
        onClick={onOpenPalette}
        className="group ml-auto flex size-10 items-center justify-center rounded-full text-frame-muted hover:bg-frame-2 hover:text-frame-fg md:ml-0 md:h-9 md:w-auto md:min-w-0 md:max-w-md md:flex-1 md:justify-start md:gap-2.5 md:rounded-[10px] md:bg-frame-2/70 md:px-3 md:text-body-sm md:ring-1 md:ring-frame-muted/15 md:hover:ring-frame-muted/35"
        aria-keyshortcuts="Control+K Meta+K"
      >
        <SearchIcon aria-hidden className="size-5 shrink-0 md:size-[18px]" />
        <span className="sr-only md:not-sr-only md:truncate">Search investments, pages, help…</span>
        <span aria-hidden className="ml-auto hidden items-center gap-1 font-sans text-caption text-frame-muted/80 lg:flex">
          {isMac ? '⌘' : 'Ctrl'} K
        </span>
      </button>
      <div className="flex items-center gap-1 md:ml-auto md:gap-3">
        <div className="hidden sm:block">
          <MarketStatusPill compact onFrame />
        </div>
        <UserMenu session={session} />
      </div>
    </header>
  )
}
