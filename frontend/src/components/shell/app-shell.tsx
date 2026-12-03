import { Outlet, useRouter } from '@tanstack/react-router'
import { useEffect, useRef, useState } from 'react'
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
  const mainRef = useRef<HTMLElement>(null)
  const router = useRouter()
  // The sheet scrolls on its own on larger screens: start each new page at its top.
  useEffect(
    () =>
      router.subscribe('onResolved', ({ pathChanged }) => {
        if (pathChanged) mainRef.current?.scrollTo({ top: 0 })
      }),
    [router],
  )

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
      {/* Frame and sheet: the navy rail and header form an L around the page, which sits on its own
          paper sheet and scrolls independently on larger screens (ADR-040). */}
      <div className="min-h-dvh bg-canvas md:grid md:h-dvh md:grid-cols-[auto_minmax(0,1fr)] md:grid-rows-[60px_minmax(0,1fr)] md:overflow-hidden md:bg-frame">
        <Sidebar collapsed={collapsed} onToggle={toggle} />
        <TopBar session={session} onOpenPalette={() => setPaletteOpen(true)} />
        <main
          id="main"
          ref={mainRef}
          tabIndex={-1}
          className="sheet relative min-w-0 bg-canvas px-4 pt-6 pb-28 outline-none sm:px-6 md:overflow-y-auto md:overscroll-contain md:rounded-tl-[var(--radius-sheet)] md:px-8 md:pt-8 md:pb-12 xl:px-12"
        >
          <OfflineBanner />
          <div className="mx-auto w-full max-w-[1400px]">
            <Outlet />
          </div>
        </main>
      </div>
      <MobileNav />
      <UpdatePrompt />
      <CommandPalette open={paletteOpen} onOpenChange={setPaletteOpen} />
    </FreshnessProvider>
  )
}
