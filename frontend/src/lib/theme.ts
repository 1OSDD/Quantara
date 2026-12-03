import { useSyncExternalStore } from 'react'

export type ThemePreference = 'light' | 'dark' | 'system'
export type ResolvedTheme = 'light' | 'dark'

const STORAGE_KEY = 'quantara.theme'
const listeners = new Set<() => void>()
const media = typeof window !== 'undefined' ? window.matchMedia('(prefers-color-scheme: dark)') : null

function readPreference(): ThemePreference {
  try {
    const v = localStorage.getItem(STORAGE_KEY)
    // Light is the default; the operating system is followed only when someone chooses "System".
    return v === 'light' || v === 'dark' || v === 'system' ? v : 'light'
  } catch {
    return 'light'
  }
}

let preference: ThemePreference = typeof window !== 'undefined' ? readPreference() : 'light'

export function resolveTheme(pref: ThemePreference): ResolvedTheme {
  if (pref === 'system') return media?.matches ? 'dark' : 'light'
  return pref
}

/** Browser and installed-app chrome match the navy frame that tops every screen. */
const FRAME = { light: '#0F1838', dark: '#050917' } as const

function apply(): void {
  const resolved = resolveTheme(preference)
  document.documentElement.setAttribute('data-theme', resolved)
  document.querySelector('meta[name="theme-color"]')?.setAttribute('content', FRAME[resolved])
  listeners.forEach((l) => l())
}

media?.addEventListener('change', () => {
  if (preference === 'system') apply()
})

export function setThemePreference(pref: ThemePreference): void {
  preference = pref
  try {
    localStorage.setItem(STORAGE_KEY, pref)
  } catch {
    /* preference still applies for this page view */
  }
  apply()
}

function subscribe(cb: () => void): () => void {
  listeners.add(cb)
  return () => listeners.delete(cb)
}

export function useTheme(): {
  preference: ThemePreference
  resolved: ResolvedTheme
  setPreference: (p: ThemePreference) => void
} {
  const pref = useSyncExternalStore(subscribe, () => preference, () => 'light' as const)
  return { preference: pref, resolved: resolveTheme(pref), setPreference: setThemePreference }
}

/** The current preference, read without subscribing (for one-off comparisons). */
export function getThemePreference(): ThemePreference {
  return preference
}
