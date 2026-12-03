import { createContext, useContext, useEffect, useId, useMemo, useSyncExternalStore, type ReactNode } from 'react'
import { worstFreshness, type Freshness } from '@/lib/metric'

/**
 * Tracks the freshness of every market value currently on screen so the top bar can show the
 * worst visible state (UI_UX_SPEC §3). Components report via `useReportFreshness`.
 */
class FreshnessStore {
  private states = new Map<string, Freshness>()
  private listeners = new Set<() => void>()
  private snapshot: Freshness[] = []

  set(id: string, state: Freshness | null) {
    if (state === null) this.states.delete(id)
    else this.states.set(id, state)
    this.snapshot = [...this.states.values()]
    this.listeners.forEach((l) => l())
  }

  subscribe = (cb: () => void) => {
    this.listeners.add(cb)
    return () => {
      this.listeners.delete(cb)
    }
  }

  getSnapshot = () => this.snapshot
}

const Ctx = createContext<FreshnessStore | null>(null)

export function FreshnessProvider({ children }: { children: ReactNode }) {
  const store = useMemo(() => new FreshnessStore(), [])
  return <Ctx.Provider value={store}>{children}</Ctx.Provider>
}

export function useReportFreshness(state: Freshness | null): void {
  const store = useContext(Ctx)
  const id = useId()
  useEffect(() => {
    store?.set(id, state)
    return () => store?.set(id, null)
  }, [store, id, state])
}

export function useVisibleFreshness(): { worst: Freshness | null; count: number } {
  const store = useContext(Ctx)
  const states = useSyncExternalStore(
    store?.subscribe ?? (() => () => {}),
    store?.getSnapshot ?? (() => [] as Freshness[]),
  )
  // "Unavailable" marks a figure that could not be calculated (e.g. too little history), not
  // stale data; it only sets the summary when nothing on screen has a value at all.
  const shown = states.filter((f) => f !== 'UNAVAILABLE')
  return { worst: worstFreshness(shown.length ? shown : states), count: states.length }
}
