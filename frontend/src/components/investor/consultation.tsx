import type { ReactNode } from 'react'
import { QuantaraMark } from '@/components/brand/mark'
import { cn } from '@/lib/cn'

/** The five profile names, most careful first (knowledge/policies/risk_limits.yaml labels). */
export const SCALE = ['Careful', 'Cautious', 'Balanced', 'Growth', 'Adventurous']


export function FromQuantara({ children }: { children: ReactNode }) {
  return (
    <div className="flex gap-3">
      <span className="mt-0.5 flex size-8 shrink-0 items-center justify-center rounded-full border border-rule bg-surface">
        <QuantaraMark className="size-4" title="" />
      </span>
      <div className="min-w-0 flex-1 rounded-[14px] rounded-tl-sm border border-line bg-surface px-4 py-3 shadow-panel">
        {children}
      </div>
    </div>
  )
}

export function FromYou({ children }: { children: ReactNode }) {
  return (
    <div className="flex justify-end">
      <p className="max-w-[80%] rounded-[14px] rounded-tr-sm bg-accent px-4 py-2.5 text-body-sm text-accent-fg">{children}</p>
    </div>
  )
}

export function Scale({ current, caption }: { current: string | null | undefined; caption: string }) {
  return (
    <figure>
      <ol className="grid grid-cols-5 gap-1" aria-label={caption}>
        {SCALE.map((s) => (
          <li key={s} aria-current={s === current ? 'true' : undefined}>
            <span className={cn('block h-1.5 rounded-full', s === current ? 'bg-accent' : 'bg-surface-2')} />
            <span className={cn('mt-1.5 block text-[0.6875rem] leading-tight', s === current ? 'font-semibold text-accent' : 'text-fg-subtle')}>
              {s}
            </span>
          </li>
        ))}
      </ol>
      <figcaption className="sr-only">{caption}</figcaption>
    </figure>
  )
}
