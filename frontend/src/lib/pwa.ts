import { useSyncExternalStore } from 'react'

/* Installable-app support: service-worker registration, updates, online state, install prompt. */

type Listener = () => void
function store<T>(initial: T) {
  let value = initial
  const listeners = new Set<Listener>()
  return {
    get: () => value,
    set: (v: T) => {
      value = v
      listeners.forEach((l) => l())
    },
    subscribe: (l: Listener) => {
      listeners.add(l)
      return () => listeners.delete(l)
    },
  }
}

const waiting = store<ServiceWorker | null>(null)
let updateAccepted = false

/** Register the worker (production builds only). A new version waits for the user's go-ahead. */
export function registerServiceWorker(): void {
  if (!('serviceWorker' in navigator) || !import.meta.env.PROD) return
  window.addEventListener('load', () => {
    void navigator.serviceWorker.register('/sw.js', { scope: '/' }).then((reg) => {
      if (reg.waiting && navigator.serviceWorker.controller) waiting.set(reg.waiting)
      reg.addEventListener('updatefound', () => {
        const next = reg.installing
        next?.addEventListener('statechange', () => {
          if (next.state === 'installed' && navigator.serviceWorker.controller) waiting.set(next)
        })
      })
      // Check for a new version when the app comes back to the foreground.
      document.addEventListener('visibilitychange', () => {
        if (document.visibilityState === 'visible') void reg.update().catch(() => undefined)
      })
    }, () => undefined)
    // Reload only when the user accepted an update. The first install also changes the
    // controller (clients.claim), and that must never reload the page under the user.
    navigator.serviceWorker.addEventListener('controllerchange', () => {
      if (!updateAccepted) return
      updateAccepted = false
      window.location.reload()
    })
  })
}

export function useUpdateWaiting(): { ready: boolean; apply: () => void } {
  const w = useSyncExternalStore(waiting.subscribe, waiting.get, () => null)
  return {
    ready: !!w,
    apply: () => {
      if (!w) return
      updateAccepted = true
      w.postMessage('SKIP_WAITING')
    },
  }
}

const online = store(typeof navigator === 'undefined' ? true : navigator.onLine)
if (typeof window !== 'undefined') {
  window.addEventListener('online', () => online.set(true))
  window.addEventListener('offline', () => online.set(false))
}
export function useOnline(): boolean {
  return useSyncExternalStore(online.subscribe, online.get, () => true)
}

interface InstallPromptEvent extends Event {
  prompt: () => Promise<void>
  userChoice: Promise<{ outcome: 'accepted' | 'dismissed' }>
}
const installPrompt = store<InstallPromptEvent | null>(null)
if (typeof window !== 'undefined') {
  window.addEventListener('beforeinstallprompt', (e) => {
    e.preventDefault()
    installPrompt.set(e as InstallPromptEvent)
  })
  window.addEventListener('appinstalled', () => installPrompt.set(null))
}

export function useInstall(): {
  standalone: boolean
  canPrompt: boolean
  prompt: () => void
  platform: 'ios' | 'android' | 'desktop'
} {
  const evt = useSyncExternalStore(installPrompt.subscribe, installPrompt.get, () => null)
  const ua = typeof navigator === 'undefined' ? '' : navigator.userAgent
  const standalone =
    typeof window !== 'undefined' &&
    (window.matchMedia('(display-mode: standalone)').matches || (navigator as Navigator & { standalone?: boolean }).standalone === true)
  const platform = /iPhone|iPad|iPod/.test(ua) || (/Macintosh/.test(ua) && 'ontouchend' in document) ? 'ios' : /Android/.test(ua) ? 'android' : 'desktop'
  return {
    standalone,
    canPrompt: !!evt,
    platform,
    prompt: () => {
      if (!evt) return
      void evt.prompt().then(() => installPrompt.set(null))
    },
  }
}
