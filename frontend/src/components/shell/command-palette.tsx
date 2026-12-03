import * as Dialog from '@radix-ui/react-dialog'
import { useNavigate } from '@tanstack/react-router'
import { Command } from 'cmdk'
import { Laptop, LogOut, Moon, Search, Sun } from 'lucide-react'
import { useLogout } from '@/lib/queries'
import { setThemePreference } from '@/lib/theme'
import { useNav } from './nav'

const itemCls =
  'flex h-10 cursor-pointer select-none items-center gap-3 rounded-md px-3 text-body-sm text-fg data-[selected=true]:bg-surface-2 [&_svg]:size-4 [&_svg]:shrink-0 [&_svg]:text-fg-muted'
const groupCls =
  '[&_[cmdk-group-heading]]:px-3 [&_[cmdk-group-heading]]:pt-3 [&_[cmdk-group-heading]]:pb-1 [&_[cmdk-group-heading]]:text-caption [&_[cmdk-group-heading]]:font-medium [&_[cmdk-group-heading]]:text-fg-subtle'

export function CommandPalette({ open, onOpenChange }: { open: boolean; onOpenChange: (o: boolean) => void }) {
  const navigate = useNavigate()
  const nav = useNav()
  const logout = useLogout()
  const run = (fn: () => void) => {
    onOpenChange(false)
    fn()
  }
  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 bg-black/30 backdrop-blur-[2px] dark:bg-black/50" />
        <Dialog.Content
          className="fixed top-[12vh] left-1/2 z-50 w-[calc(100vw-2rem)] max-w-xl -translate-x-1/2 overflow-hidden rounded-[var(--radius-panel)] border border-line bg-surface shadow-[var(--shadow-overlay)]"
          aria-describedby={undefined}
        >
          <Dialog.Title className="sr-only">Search and commands</Dialog.Title>
          <Command label="Search and commands" loop>
            <div className="flex items-center gap-2 border-b border-line px-4">
              <Search aria-hidden className="size-4 text-fg-muted" />
              <Command.Input
                placeholder="Jump to a page or run a command…"
                className="h-12 flex-1 bg-transparent text-body-sm text-fg outline-none placeholder:text-fg-subtle"
              />
            </div>
            <Command.List className="max-h-[min(60vh,420px)] overflow-y-auto p-1.5">
              <Command.Empty className="px-3 py-8 text-center text-body-sm text-fg-muted">
                No matches. Asset search arrives with Markets (P1).
              </Command.Empty>
              <Command.Group heading="Go to" className={groupCls}>
                {nav.all.map((item) => (
                  <Command.Item
                    key={item.to}
                    value={`${item.label} ${item.description} ${(item.keywords ?? []).join(' ')}`}
                    onSelect={() => run(() => void navigate({ to: item.to }))}
                    className={itemCls}
                  >
                    <item.icon aria-hidden />
                    <span>{item.label}</span>
                    <span className="truncate text-dense text-fg-subtle">{item.description}</span>
                  </Command.Item>
                ))}
              </Command.Group>
              <Command.Group heading="Appearance" className={groupCls}>
                <Command.Item onSelect={() => run(() => setThemePreference('light'))} className={itemCls}>
                  <Sun aria-hidden /> Use light theme
                </Command.Item>
                <Command.Item onSelect={() => run(() => setThemePreference('dark'))} className={itemCls}>
                  <Moon aria-hidden /> Use dark theme
                </Command.Item>
                <Command.Item onSelect={() => run(() => setThemePreference('system'))} className={itemCls}>
                  <Laptop aria-hidden /> Match system theme
                </Command.Item>
              </Command.Group>
              <Command.Group heading="Account" className={groupCls}>
                <Command.Item
                  onSelect={() =>
                    run(() => logout.mutate(undefined, { onError: () => window.alert('Sign-out did not complete. Please try again.') }))
                  }
                  className={itemCls}
                >
                  <LogOut aria-hidden /> Sign out
                </Command.Item>
              </Command.Group>
            </Command.List>
          </Command>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  )
}
