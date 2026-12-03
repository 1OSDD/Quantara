import {
  Archive,
  CircleSlash,
  Clock,
  History,
  Moon,
  Radio,
  TriangleAlert,
  CalendarCheck,
  type LucideIcon,
} from 'lucide-react'
import { cn } from '@/lib/cn'
import type { Freshness, PriceBasis } from '@/lib/metric'
import { BASIS_LABEL } from '@/lib/metric'

const STATES: Record<
  Freshness,
  { label: string; icon: LucideIcon; tone: string; description: string }
> = {
  LIVE: { label: 'Live', icon: Radio, tone: 'text-positive', description: 'Streamed in real time (IEX single venue).' },
  DELAYED: { label: 'Delayed', icon: Clock, tone: 'text-info', description: 'Delayed quote; the delay is shown.' },
  END_OF_DAY: { label: 'End of day', icon: CalendarCheck, tone: 'text-fg-muted', description: 'Validated daily close.' },
  MARKET_CLOSED: { label: 'Market closed', icon: Moon, tone: 'text-fg-muted', description: 'Last close while the market is closed.' },
  STALE: { label: 'Stale', icon: TriangleAlert, tone: 'text-warning', description: 'Older than expected for the market state.' },
  CACHED: { label: 'Cached', icon: Archive, tone: 'text-warning', description: 'Provider unavailable; last cached value with its age.' },
  UNAVAILABLE: { label: 'Unavailable', icon: CircleSlash, tone: 'text-negative', description: 'No trustworthy value; nothing is substituted.' },
  REPLAY: { label: 'Replay', icon: History, tone: 'text-replay', description: 'Deterministic historical replay — not live data.' },
}

export function freshnessMeta(state: Freshness) {
  return STATES[state]
}

/** Colour + icon + text, never colour alone (UI_UX_SPEC §4). */
export function FreshnessBadge({
  state,
  basis,
  detail,
  className,
}: {
  state: Freshness
  basis?: PriceBasis | null
  detail?: string
  className?: string
}) {
  const meta = STATES[state]
  const Icon = meta.icon
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1 text-caption font-medium',
        meta.tone,
        className,
      )}
      data-freshness={state}
    >
      <Icon aria-hidden className="size-3" strokeWidth={2} />
      <span>
        {meta.label}
        {detail ? ` · ${detail}` : ''}
      </span>
      {basis ? (
        <abbr
          title={BASIS_LABEL[basis].long}
          className={cn(
            'ml-0.5 border-l border-line pl-1 font-mono no-underline',
            basis === 'split_only' ? 'text-warning' : 'text-fg-muted',
          )}
        >
          {BASIS_LABEL[basis].short}
        </abbr>
      ) : null}
    </span>
  )
}
