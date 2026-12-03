import { useQuery } from '@tanstack/react-query'
import { useEffect } from 'react'
import { accountQuery, useSavePreferences } from './account'
import { getThemePreference, setThemePreference, useTheme, type ThemePreference } from './theme'

/**
 * The theme follows the account across devices. The browser copy (theme.ts) only paints the
 * first frame before the account loads. An explicit choice saved on the server wins; a choice
 * made in this browser before accounts stored it is uploaded once.
 */
export function useThemeSync(): void {
  const account = useQuery(accountQuery)
  const { mutate } = useSavePreferences()
  const prefs = account.data?.preferences
  // Runs when the account's stored theme changes, not on every local change.
  useEffect(() => {
    if (!prefs) return
    const preference = getThemePreference()
    if (prefs.theme !== 'system') {
      if (prefs.theme !== preference) setThemePreference(prefs.theme)
    } else if (preference !== 'system') {
      mutate({ ...prefs, theme: preference })
    }
  }, [prefs, mutate])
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
      const prefs = account.data?.preferences ?? { goal: null, exclusions: [], theme: 'system' as const }
      save.mutate({ ...prefs, theme: p })
    },
  }
}
