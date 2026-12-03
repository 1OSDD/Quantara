import { useQuery } from '@tanstack/react-query'
import { Check, GripVertical, Plus, Search } from 'lucide-react'
import { useEffect, useState } from 'react'
import { AssetLogo } from '@/components/market/market-bits'
import { Skeleton } from '@/components/ui/primitives'
import { cn } from '@/lib/cn'
import { marketPageQuery, type InstrumentSummary, type MarketCategory } from '@/lib/domain'
import { formatPercent } from '@/lib/format'

export interface StudioItem {
  symbol: string
  name: string
  type?: string
  asset_class: string
  sector?: string | null
}

const focusOnce = (el: HTMLInputElement | null) => el?.focus({ preventScroll: true })

export const DRAG_TYPE = 'application/x-quantara-symbol'

const CATEGORIES: Array<{ key: MarketCategory; label: string }> = [
  { key: 'stocks', label: 'Companies' },
  { key: 'etfs', label: 'Funds' },
  { key: 'bonds', label: 'Bonds' },
  { key: 'commodities', label: 'Gold' },
  { key: 'crypto', label: 'Crypto' },
  { key: 'real_estate', label: 'Real estate' },
  { key: 'cash', label: 'Cash' },
]

export const toItem = (i: Pick<InstrumentSummary, 'symbol' | 'name' | 'type' | 'asset_class' | 'sector'>): StudioItem => ({
  symbol: i.symbol,
  name: i.name,
  type: i.type,
  asset_class: i.asset_class,
  sector: i.sector,
})

/** Searchable investment library. Rows can be dragged into the portfolio (pointer devices) or
 * added with their button (touch, keyboard, screen readers). */
export function Library({
  held,
  onAdd,
  draggable = true,
  className,
  autoFocus = false,
}: {
  held: Set<string>
  onAdd: (item: StudioItem) => void
  draggable?: boolean
  className?: string
  autoFocus?: boolean
}) {
  const [category, setCategory] = useState<MarketCategory>('stocks')
  const [text, setText] = useState('')
  const [q, setQ] = useState('')
  useEffect(() => {
    const t = setTimeout(() => setQ(text.trim()), 200)
    return () => clearTimeout(t)
  }, [text])
  const page = useQuery(
    marketPageQuery({
      category: q ? 'all' : category,
      q,
      sort: category === 'stocks' && !q ? 'size' : 'traded',
      descending: true,
      limit: 40,
      offset: 0,
    }),
  )
  const items = page.data?.items ?? []
  return (
    <div className={cn('flex min-h-0 flex-col', className)}>
      <label className="relative block">
        <span className="sr-only">Add an investment</span>
        <Search aria-hidden className="pointer-events-none absolute top-1/2 left-3.5 size-4 -translate-y-1/2 text-fg-subtle" />
        <input
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="Add an investment: name, symbol or cash"
          ref={autoFocus ? focusOnce : undefined}
          className="h-11 w-full rounded-[10px] border border-line bg-surface pr-3 pl-10 text-body-sm text-fg placeholder:text-fg-subtle focus:border-accent focus:outline-none"
        />
      </label>
      {!q ? (
        <fieldset className="scrollbar-none -mx-1 mt-3 flex min-w-0 gap-1 overflow-x-auto border-0 px-1 pb-1">
          <legend className="sr-only">Categories</legend>
          {CATEGORIES.map((c) => (
            <button
              key={c.key}
              type="button"
              aria-pressed={category === c.key}
              onClick={() => setCategory(c.key)}
              className={cn(
                'h-8 shrink-0 rounded-[8px] px-3 text-dense font-medium transition-colors',
                category === c.key ? 'bg-fg text-canvas' : 'text-fg-muted hover:bg-surface-2 hover:text-fg',
              )}
            >
              {c.label}
            </button>
          ))}
        </fieldset>
      ) : (
        <p className="mt-3 text-caption text-fg-subtle">Results for “{q}”</p>
      )}
      <div className="mt-2 min-h-0 flex-1 overflow-y-auto overscroll-contain">
        {page.isPending ? <Skeleton className="mt-2 h-64 w-full" /> : null}
        {page.data && items.length === 0 ? <p className="py-6 text-center text-dense text-fg-muted">Nothing matches “{q}”.</p> : null}
        <ul aria-label={q ? 'Search results' : 'Investments'} className="divide-y divide-line">
          {items.map((i) => {
            const isHeld = held.has(i.symbol)
            const r1 = i.return_1y?.value
            return (
              <li key={i.symbol}>
                <div
                draggable={draggable && !isHeld}
                onDragStart={(e) => {
                  e.dataTransfer.setData(DRAG_TYPE, JSON.stringify(toItem(i)))
                  e.dataTransfer.setData('text/plain', i.symbol)
                  e.dataTransfer.effectAllowed = 'copy'
                }}
                className={cn('group flex items-center gap-3 py-2.5', draggable && !isHeld && 'cursor-grab active:cursor-grabbing')}
              >
                {draggable ? (
                  <GripVertical aria-hidden className={cn('-mr-1.5 size-3.5 shrink-0 text-fg-subtle/0 transition-colors', !isHeld && 'group-hover:text-fg-subtle')} />
                ) : null}
                <AssetLogo item={i} size="sm" />
                <span className="min-w-0 flex-1 leading-tight">
                  <span className="block truncate text-body-sm font-medium text-fg">{i.name}</span>
                  <span className="figure block truncate text-caption text-fg-subtle">
                    {i.symbol}
                    {typeof r1 === 'number' ? (
                      <span className={cn('ml-2', r1 >= 0 ? 'text-positive' : 'text-negative')}>
                        {formatPercent(r1, { dp: 0, signed: true })} 1y
                      </span>
                    ) : null}
                  </span>
                </span>
                <button
                  type="button"
                  onClick={() => onAdd(toItem(i))}
                  disabled={isHeld}
                  aria-label={isHeld ? `${i.name} (${i.symbol}) is in the portfolio` : `Add ${i.name} (${i.symbol})`}
                  className={cn(
                    'flex size-9 shrink-0 items-center justify-center rounded-full transition-[background-color,transform] active:scale-90',
                    isHeld ? 'text-positive' : 'text-accent hover:bg-accent-weak',
                  )}
                >
                  {isHeld ? <Check aria-hidden className="size-4" /> : <Plus aria-hidden className="size-[18px]" />}
                </button>
                </div>
              </li>
            )
          })}
        </ul>
      </div>
    </div>
  )
}
