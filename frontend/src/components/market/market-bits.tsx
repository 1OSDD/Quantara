import {
  ArrowDownRight,
  ArrowUpRight,
  Banknote,
  Bitcoin,
  Building2,
  Coins,
  Gem,
  Landmark,
  Layers,
  Minus,
  type LucideIcon,
} from 'lucide-react'
import { useId, useState } from 'react'
import { cn } from '@/lib/cn'
import { formatPercent } from '@/lib/format'
import logoManifest from '@/lib/logos.json'

/** Asset-class colour and icon. Colour is never the only cue: each class also has an icon or a
 * text label next to it. */
export const ASSET_CLASS: Record<string, { label: string; color: string; bg: string; icon: LucideIcon }> = {
  equity: { label: 'Stocks', color: 'text-ac-equity', bg: 'bg-ac-equity', icon: Layers },
  bond: { label: 'Bonds', color: 'text-ac-bond', bg: 'bg-ac-bond', icon: Landmark },
  commodity: { label: 'Gold & commodities', color: 'text-ac-commodity', bg: 'bg-ac-commodity', icon: Gem },
  real_estate: { label: 'Real estate', color: 'text-ac-real-estate', bg: 'bg-ac-real-estate', icon: Building2 },
  crypto: { label: 'Crypto', color: 'text-ac-crypto', bg: 'bg-ac-crypto', icon: Bitcoin },
  cash: { label: 'Cash', color: 'text-ac-cash', bg: 'bg-ac-cash', icon: Banknote },
}

/** Sector colours for company monograms (a fixed map, so the same company always looks the same). */
const SECTOR_TONE: Record<string, string> = {
  'Information Technology': 'bg-ac-equity',
  'Communication Services': 'bg-[#5B4BB7] dark:bg-[#A99CF0]',
  'Consumer Discretionary': 'bg-ac-crypto',
  'Consumer Staples': 'bg-[#4D7C0F] dark:bg-[#A3CF6A]',
  'Health Care': 'bg-[#BE185D] dark:bg-[#F290BD]',
  Financials: 'bg-[#1E3A5F] dark:bg-[#8FB2DA]',
  Industrials: 'bg-[#57534E] dark:bg-[#C3BDB4]',
  Energy: 'bg-[#9A3412] dark:bg-[#F4A375]',
  Materials: 'bg-ac-commodity',
  Utilities: 'bg-ac-bond',
  'Real Estate': 'bg-ac-real-estate',
}

interface LogoSubject {
  symbol: string
  name: string
  type?: string
  asset_class?: string
  sector?: string | null
}

function initials(name: string): string {
  const words = name
    .replace(/\b(Inc|Corp|Corporation|Company|Co|Ltd|plc|Holdings|Group|The|Class [A-Z])\b\.?/gi, '')
    .replace(/[^A-Za-z0-9& ]/g, ' ')
    .split(/\s+/)
    .filter(Boolean)
  const first = words[0]?.[0] ?? '?'
  const second = words.length > 1 ? (words[1]?.[0] ?? '') : (words[0]?.[1] ?? '')
  return (first + second).toUpperCase()
}

const LOGOS = (logoManifest as { logos: Record<string, { file: string }> }).logos

/** Cached logo path for a symbol, or null (see scripts/build_logo_cache.py). */
export function logoFor(symbol: string): string | null {
  return LOGOS[symbol]?.file ?? null
}

/**
 * The visual mark for an investment. Company and crypto logos come from a local cache built from
 * Wikimedia Commons (freely licensed files only, credited on the Logo credits page); they identify
 * the company and imply no endorsement. Without a cached logo, a company gets a monogram on its
 * sector's colour and a fund, bond, gold or cash holding its asset-class icon. Never a broken image.
 */
export function AssetLogo({ item, size = 'md' }: { item: LogoSubject; size?: 'xs' | 'sm' | 'md' | 'lg' | 'xl' }) {
  const [failed, setFailed] = useState(false)
  const box =
    size === 'xl'
      ? 'size-16 text-[1.25rem] rounded-2xl'
      : size === 'lg'
        ? 'size-12 text-[1rem] rounded-xl'
        : size === 'sm'
          ? 'size-7 text-[0.625rem] rounded-lg'
          : size === 'xs'
            ? 'size-5 text-[0.5rem] rounded-md'
            : 'size-9 text-[0.75rem] rounded-[10px]'
  const iconSize = size === 'xl' ? 'size-8' : size === 'lg' ? 'size-6' : size === 'sm' ? 'size-3.5' : size === 'xs' ? 'size-3' : 'size-[1.125rem]'
  const src = logoFor(item.symbol)
  if (src && !failed) {
    return (
      <span
        aria-hidden
        className={cn('inline-flex shrink-0 items-center justify-center overflow-hidden border border-line bg-white', box, size === 'sm' || size === 'xs' ? 'p-0.5' : 'p-1')}
      >
        <img src={src} alt="" loading="lazy" decoding="async" onError={() => setFailed(true)} className="max-h-full max-w-full object-contain" />
      </span>
    )
  }
  if (item.type === 'EQUITY') {
    const tone = SECTOR_TONE[item.sector ?? ''] ?? 'bg-ac-equity'
    return (
      <span
        aria-hidden
        className={cn('inline-flex shrink-0 items-center justify-center font-semibold tracking-tight text-white dark:text-canvas', tone, box)}
      >
        {initials(item.name)}
      </span>
    )
  }
  const cls = item.symbol === 'BTC/USD' || item.symbol === 'ETH/USD' ? ASSET_CLASS.crypto : (ASSET_CLASS[item.asset_class ?? 'equity'] ?? ASSET_CLASS.equity)
  const Icon = item.symbol === 'ETH/USD' ? Coins : (cls?.icon ?? Layers)
  return (
    <span aria-hidden className={cn('inline-flex shrink-0 items-center justify-center border border-line bg-surface', box)}>
      <Icon className={cn(iconSize, cls?.color)} strokeWidth={1.75} />
    </span>
  )
}

/** Shape-only trend line. The figures shown beside it carry the numbers and their provenance. */
export function Sparkline({
  values,
  width = 96,
  height = 28,
  className,
}: {
  values: number[]
  width?: number
  height?: number
  className?: string
}) {
  const gid = useId()
  if (values.length < 2) return <span aria-hidden className={cn('inline-block', className)} style={{ width, height }} />
  const lo = Math.min(...values)
  const hi = Math.max(...values)
  const span = hi - lo || 1
  const pts = values.map((v, i) => [(i / (values.length - 1)) * width, height - 2 - ((v - lo) / span) * (height - 4)] as const)
  const d = pts.map(([x, y], i) => `${i ? 'L' : 'M'}${x.toFixed(1)},${y.toFixed(1)}`).join(' ')
  const first = values[0] ?? 0
  const last = values[values.length - 1] ?? 0
  const up = last >= first
  const stroke = up ? 'var(--positive)' : 'var(--negative)'
  return (
    <svg aria-hidden width={width} height={height} viewBox={`0 0 ${width} ${height}`} className={cn('shrink-0 overflow-visible', className)}>
      <defs>
        <linearGradient id={gid} x1="0" x2="0" y1="0" y2="1">
          <stop offset="0%" stopColor={stroke} stopOpacity="0.18" />
          <stop offset="100%" stopColor={stroke} stopOpacity="0" />
        </linearGradient>
      </defs>
      <path d={`${d} L${width},${height} L0,${height} Z`} fill={`url(#${gid})`} />
      <path d={d} fill="none" stroke={stroke} strokeWidth="1.5" strokeLinejoin="round" strokeLinecap="round" />
    </svg>
  )
}

/** A signed change with an arrow and a tinted background: sign, arrow and colour together, so the
 * direction never depends on colour alone. */
export function ChangeChip({
  value,
  dp = 2,
  size = 'md',
  suffix,
  format,
  epsilon,
}: {
  value: number | null | undefined
  epsilon?: number
  dp?: number
  size?: 'sm' | 'md'
  suffix?: string
  format?: (v: number) => string
}) {
  if (value === null || value === undefined) return <span className="text-dense text-fg-subtle">—</span>
  // A change that rounds to zero at the shown precision is neutral (no arrow, no colour, no
  // sign), so "+0.00%" never appears green. Callers with their own format pass ``epsilon``.
  const eps = epsilon ?? 0.5 * 10 ** -(dp + 2)
  const up = value >= eps
  const down = value <= -eps
  const Icon = up ? ArrowUpRight : down ? ArrowDownRight : Minus
  const text = format ? format(up || down ? value : 0) : formatPercent(up || down ? value : 0, { dp, signed: up || down })
  return (
    <span
      className={cn(
        'figure inline-flex items-center gap-0.5 rounded-md font-semibold whitespace-nowrap',
        size === 'sm' ? 'px-1.5 py-0.5 text-caption' : 'px-2 py-0.5 text-dense',
        up ? 'bg-positive-weak text-positive' : down ? 'bg-negative-weak text-negative' : 'bg-surface-2 text-fg-muted',
      )}
    >
      <Icon aria-hidden className={size === 'sm' ? 'size-3' : 'size-3.5'} strokeWidth={2.25} />
      <span className="sr-only">{up ? 'Up ' : down ? 'Down ' : 'Unchanged '}</span>
      {text}
      {suffix ? <span className="ml-0.5 font-normal opacity-80">{suffix}</span> : null}
    </span>
  )
}
