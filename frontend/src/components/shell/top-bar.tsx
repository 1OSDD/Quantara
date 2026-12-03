import * as DropdownMenu from '@radix-ui/react-dropdown-menu'
import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { Check, ChevronDown, Laptop, LogOut, MessageSquareText, Moon, Search, Settings, Sun } from 'lucide-react'
import { QuantaraMark } from '@/components/brand/mark'
import { Button } from '@/components/ui/button'
import { Dot, Kbd, Tooltip } from '@/components/ui/primitives'
import { isLabUser } from '@/lib/access'
import { cn } from '@/lib/cn'
import { formatEt } from '@/lib/format'
import { marketStatusQuery, useLogout, type Session } from '@/lib/queries'
import { type ThemePreference } from '@/lib/theme'
import { useThemeChoice } from '@/lib/theme-sync'
import { LAB_NAV } from './nav'

const REASON_LABEL: Record<string, string> = {
  weekend: 'Weekend',
  holiday: 'Holiday',
  pre_open: 'Pre-market',
  after_close: 'After hours',
  session: 'Open',
}

export function MarketStatusPill({ compact = false }: { compact?: boolean }) {
  const { data, isError } = useQuery(marketStatusQuery)
  if (isError) {
    return (
      <span className="inline-flex h-8 items-center gap-2 rounded-full border border-line px-3 text-dense text-fg-muted">
        <Dot tone="neutral" /> Market clock unavailable
      </span>
    )
  }
  if (!data) return <span className="h-8 w-44 animate-pulse rounded-full bg-surface-2" aria-hidden />
  const open = data.state === 'open'
  const short = open ? 'US market open' : 'US market closed'
  const detail = open
    ? ` · closes ${formatEt(data.next_close_et)}${data.is_early_close ? ' (early)' : ''}`
    : ` · opens ${formatEt(data.next_open_et, { weekday: true })}`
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
        className="inline-flex h-8 items-center gap-2 rounded-full border border-line bg-surface px-3 text-dense text-fg hover:bg-surface-2"
      >
        <Dot tone={open ? 'positive' : 'neutral'} pulse={open} />
        <span className="tabular">
          {short}
          <span className={cn(compact && 'hidden xl:inline')}>{detail}</span>
        </span>
      </button>
    </Tooltip>
  )
}

const THEME_OPTIONS: Array<{ value: ThemePreference; label: string; icon: typeof Sun }> = [
  { value: 'light', label: 'Light', icon: Sun },
  { value: 'dark', label: 'Dark', icon: Moon },
  { value: 'system', label: 'System', icon: Laptop },
]

const menuItem =
  'flex h-8 cursor-pointer select-none items-center gap-2 rounded-md px-2 text-body-sm text-fg outline-none data-[highlighted]:bg-surface-2 [&_svg]:size-4 [&_svg]:text-fg-muted'

function UserMenu({ session }: { session: Session }) {
  const { preference, choose: setPreference } = useThemeChoice()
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
          className="flex h-9 items-center gap-1.5 rounded-full pr-1.5 pl-0.5 hover:bg-surface-2"
        >
          <span className="flex size-8 items-center justify-center rounded-full bg-accent-weak text-caption font-semibold text-accent">
            {initials}
          </span>
          <ChevronDown aria-hidden className="size-3.5 text-fg-muted" />
          <span className="sr-only">Account menu</span>
        </button>
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content
          align="end"
          sideOffset={8}
          className="z-50 max-h-[calc(100dvh-5rem)] w-64 overflow-y-auto rounded-[var(--radius-panel)] border border-line bg-surface p-1.5 shadow-[var(--shadow-overlay)]"
        >
          <div className="px-2 pt-1.5 pb-2">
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
          <DropdownMenu.Separator className="my-1 h-px bg-line" />
          <DropdownMenu.Label className="px-2 py-1 text-caption text-fg-muted">Theme</DropdownMenu.Label>
          <DropdownMenu.RadioGroup value={preference} onValueChange={(v) => setPreference(v as ThemePreference)}>
            {THEME_OPTIONS.map((o) => (
              <DropdownMenu.RadioItem key={o.value} value={o.value} className={menuItem}>
                <o.icon aria-hidden />
                {o.label}
                <DropdownMenu.ItemIndicator className="ml-auto">
                  <Check aria-hidden className="!text-accent" />
                </DropdownMenu.ItemIndicator>
              </DropdownMenu.RadioItem>
            ))}
          </DropdownMenu.RadioGroup>
          <DropdownMenu.Separator className="my-1 h-px bg-line" />
          <DropdownMenu.Item asChild className={menuItem}>
            <Link to="/settings">
              <Settings aria-hidden /> Settings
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
    <header className="sticky top-0 z-30 flex h-14 shrink-0 items-center gap-2 border-b border-line bg-surface/95 px-3 pt-[env(safe-area-inset-top)] backdrop-blur-md supports-[backdrop-filter]:bg-surface/85 sm:px-5 [box-sizing:content-box]">
      <Link to="/" className="mr-1 md:hidden" aria-label="Quantara home">
        <QuantaraMark className="size-7" />
      </Link>
      <button
        type="button"
        onClick={onOpenPalette}
        className="group flex h-9 min-w-0 flex-1 items-center gap-2 rounded-[var(--radius-control)] border border-line bg-surface px-3 text-body-sm text-fg-muted transition-colors hover:border-line-strong sm:max-w-sm"
        aria-keyshortcuts="Control+K Meta+K"
      >
        <Search aria-hidden className="size-4 shrink-0" />
        <span className="truncate">Search or jump to…</span>
        <span className="ml-auto hidden items-center gap-0.5 sm:flex">
          <Kbd>{isMac ? '⌘' : 'Ctrl'}</Kbd>
          <Kbd>K</Kbd>
        </span>
      </button>
      <div className="ml-auto flex items-center gap-2">
        <div className="hidden sm:block">
          <MarketStatusPill compact />
        </div>
        <Tooltip side="bottom" content="Advisor">
          <Button variant="ghost" size="icon" asChild className="hidden md:inline-flex">
            <Link to="/advisor" aria-label="Advisor">
              <MessageSquareText aria-hidden />
            </Link>
          </Button>
        </Tooltip>
        <UserMenu session={session} />
      </div>
    </header>
  )
}
