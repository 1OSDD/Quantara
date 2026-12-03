import { Download, RefreshCw, Share, SquarePlus, WifiOff } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { useInstall, useOnline, useUpdateWaiting } from '@/lib/pwa'

/** Shown while the device has no connection. Nothing is served from memory instead. */
export function OfflineBanner() {
  const online = useOnline()
  if (online) return null
  return (
    <output className="mx-auto mb-5 flex max-w-[1400px] items-center gap-2 rounded-[var(--radius-control)] border border-warning/30 bg-warning-weak px-4 py-2 text-dense text-fg">
      <WifiOff aria-hidden className="size-4 shrink-0 text-warning" />
      You are offline. Prices, analysis and the Advisor need a connection; nothing here is updated until you are back.
    </output>
  )
}

/** A new version has been downloaded; it is applied only when the user agrees. */
export function UpdatePrompt() {
  const { ready, apply } = useUpdateWaiting()
  if (!ready) return null
  return (
    <output
      className="animate-rise fixed inset-x-3 bottom-[calc(env(safe-area-inset-bottom)+4.5rem)] z-50 mx-auto flex max-w-md items-center gap-3 rounded-[var(--radius-panel)] border border-line bg-surface px-4 py-3 shadow-[var(--shadow-overlay)] md:bottom-6"
    >
      <RefreshCw aria-hidden className="size-4 shrink-0 text-accent" />
      <p className="flex-1 text-dense text-fg">A new version of Quantara is ready.</p>
      <Button size="sm" variant="primary" onClick={apply}>
        Reload
      </Button>
    </output>
  )
}

/** Install guidance for Settings: the browser's own prompt when offered, otherwise steps. */
export function InstallGuide() {
  const { standalone, canPrompt, prompt, platform } = useInstall()
  if (standalone)
    return <p className="text-body-sm text-fg-muted">Quantara is installed on this device and opens in its own window.</p>
  return (
    <div className="space-y-3 text-body-sm text-fg-muted">
      <p>Add Quantara to your home screen to open it like an app, full screen, with its own icon.</p>
      {canPrompt ? (
        <Button variant="primary" onClick={prompt}>
          <Download aria-hidden /> Install Quantara
        </Button>
      ) : platform === 'ios' ? (
        <ol className="list-decimal space-y-1 pl-5">
          <li>
            Open Quantara in <span className="font-medium text-fg">Safari</span>.
          </li>
          <li>
            Tap <Share aria-label="Share" className="inline size-4 align-text-bottom" /> <span className="font-medium text-fg">Share</span>.
          </li>
          <li>
            Choose <SquarePlus aria-hidden className="inline size-4 align-text-bottom" />{' '}
            <span className="font-medium text-fg">Add to Home Screen</span>, then <span className="font-medium text-fg">Add</span>.
          </li>
        </ol>
      ) : (
        <p>
          In Chrome or Edge, open the browser menu and choose <span className="font-medium text-fg">Install app</span> (or{' '}
          <span className="font-medium text-fg">Add to Home screen</span> on Android).
        </p>
      )}
      <p className="text-caption text-fg-subtle">
        The installed app still needs a connection: it never shows prices or analysis from memory, and it stores nothing
        personal on the device.
      </p>
    </div>
  )
}
