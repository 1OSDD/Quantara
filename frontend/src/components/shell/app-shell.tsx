import { Outlet } from '@tanstack/react-router'
import { useEffect, useState } from 'react'
import { FreshnessProvider } from '@/components/data/freshness-registry'
import type { Session } from '@/lib/queries'
import { useThemeSync } from '@/lib/theme-sync'
import { CommandPalette } from './command-palette'
import { MobileNav } from './mobile-nav'
import { OfflineBanner, UpdatePrompt } from './pwa'
import { Sidebar } from './sidebar'
import { TopBar } from './top-bar'

const COLLAPSE_KEY = 'quantara.sidebar.collapsed'

function readCollapsed(): boolean {
  try {
    return localStorage.getItem(COLLAPSE_KEY) === '1'
  } catch {
    return false
  }
}

/** Collapsed icon rail between 768 and 1279px; user-collapsible at ≥1280px (UI_UX_SPEC §11). */
function useSidebarCollapsed(): [boolean, () => void] {
  const [userCollapsed, setUserCollapsed] = useState(readCollapsed)
  const [narrow, setNarrow] = useState(() => window.matchMedia('(max-width: 1279px)').matches)
  useEffect(() => {
    const mq = window.matchMedia('(max-width: 1279px)')
    const onChange = () => setNarrow(mq.matches)
    mq.addEventListener('change', onChange)
    return () => mq.removeEventListener('change', onChange)
  }, [])
  const toggle = () =>
    setUserCollapsed((c) => {
      try {
        localStorage.setItem(COLLAPSE_KEY, c ? '0' : '1')
      } catch {
        /* per-view only */
      }
      return !c
    })
  return [narrow || userCollapsed, toggle]
}

export function AppShell({ session }: { session: Session }) {
  useThemeSync()
  const [collapsed, toggle] = useSidebarCollapsed()
  const [paletteOpen, setPaletteOpen] = useState(false)

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        setPaletteOpen((o) => !o)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  return (
    <FreshnessProvider>
      <a
        href="#main"
        className="sr-only z-50 rounded-md bg-accent px-3 py-2 text-accent-fg focus:not-sr-only focus:fixed focus:top-2 focus:left-2"
      >
        Skip to content
      </a>
      <div className="flex min-h-dvh bg-canvas">
        <Sidebar collapsed={collapsed} onToggle={toggle} />
        <div className="flex min-w-0 flex-1 flex-col">
          <TopBar session={session} onOpenPalette={() => setPaletteOpen(true)} />
          <OfflineBanner />
          <main id="main" tabIndex={-1} className="flex-1 px-4 pt-6 pb-24 outline-none sm:px-6 md:pb-10 lg:px-8">
            <div className="mx-auto w-full max-w-[1440px]">
              <Outlet />
            </div>
          </main>
        </div>
      </div>
      <MobileNav />
      <UpdatePrompt />
      <CommandPalette open={paletteOpen} onOpenChange={setPaletteOpen} />
    </FreshnessProvider>
  )
}
