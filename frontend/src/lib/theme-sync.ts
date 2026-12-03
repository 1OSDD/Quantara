import { useQuery } from '@tanstack/react-query'
import { useEffect } from 'react'
import { accountQuery, useSavePreferences } from './account'
import { getThemePreference, setThemePreference, useTheme, type ThemePreference } from './theme'

/**
 * The theme follows the account across devices. The browser copy (theme.ts) only paints the
 * first frame before the account loads; the account's saved choice then applies. Accounts that
 * never chose are light (the server's default), never switched by the operating system.
 */
export function useThemeSync(): void {
  const account = useQuery(accountQuery)
  const theme = account.data?.preferences.theme
  // Runs when the account's stored theme changes, not on every local change.
  useEffect(() => {
    if (theme && theme !== getThemePreference()) setThemePreference(theme)
  }, [theme])
}

/** Theme choice for menus and settings: applies at once and saves to the account. */
export function useThemeChoice(): { preference: ThemePreference; choose: (p: ThemePreference) => void } {
  const { preference } = useTheme()
  const account = useQuery(accountQuery)
  const save = useSavePreferences()
  return {
    preference,
    choose: (p) => {
      setThemePreference(p)
      const prefs = account.data?.preferences ?? { goal: null, exclusions: [], theme: 'light' as const }
      save.mutate({ ...prefs, theme: p })
    },
  }
}
