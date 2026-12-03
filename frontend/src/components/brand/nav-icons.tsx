import type { ReactNode, SVGProps } from 'react'

/** Quantara's icon family, drawn for this product on a 24px grid: 1.5px strokes with round caps
 * and joins, a 2px safe margin, and optical sizing (round shapes reach slightly further than
 * square ones). Every destination has an outline form and a filled form for the active state.
 * Cut-outs in filled forms use `--knock` (the surface behind the icon), so they read on the navy
 * rail and on the light tab bar alike. The shared motif is the compass sparkle from the logo. */
export type NavIconProps = Omit<SVGProps<SVGSVGElement>, 'ref'> & { strokeWidth?: number | string; filled?: boolean }

function Base({ strokeWidth = 1.5, filled: _filled, children, ...props }: NavIconProps & { children: ReactNode }) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 24 24"
      width={24}
      height={24}
      fill="none"
      stroke="currentColor"
      strokeWidth={strokeWidth}
      strokeLinecap="round"
      strokeLinejoin="round"
      {...props}
    >
      {children}
    </svg>
  )
}

const KNOCK = 'var(--knock, var(--surface))'

/** The compass sparkle: four concave points around (cx, cy), r from centre to tip. */
const sparkle = (cx: number, cy: number, r: number) => {
  const n = (v: number) => Math.round(v * 100) / 100
  const a = n(r * 0.1)
  const b = n(r * 0.6)
  const c = n(r - b)
  const d = n(r - a)
  return `M${cx} ${n(cy - r)}c${a} ${b} ${c} ${d} ${r} ${r}c-${b} ${a}-${d} ${c}-${r} ${r}c-${a}-${b}-${c}-${d}-${r}-${r}c${b}-${a} ${d}-${c} ${r}-${r}Z`
}

/** Home: a pitched roof with deep eaves over a house with an arched door. */
export function HomeIcon({ filled, ...p }: NavIconProps) {
  return (
    <Base {...p}>
      {filled ? (
        <>
          <path d="M5.25 9.5 12 4.3l6.75 5.2v9.25a1.75 1.75 0 0 1-1.75 1.75H7a1.75 1.75 0 0 1-1.75-1.75Z" fill="currentColor" />
          <path d="M10.1 20.6v-3.7a1.9 1.9 0 0 1 3.8 0v3.7Z" fill={KNOCK} stroke="none" />
        </>
      ) : (
        <>
          <path d="M5.25 9.6v9.15c0 .97.78 1.75 1.75 1.75h10c.97 0 1.75-.78 1.75-1.75V9.6" />
          <path d="M10.1 20.5v-3.6a1.9 1.9 0 0 1 3.8 0v3.6" />
        </>
      )}
      <path d="M3 11.2 12 4.25l9 6.95" />
    </Base>
  )
}

/** Markets: three candles stepping upwards. */
export function MarketsIcon({ filled, ...p }: NavIconProps) {
  const f = filled ? 'currentColor' : 'none'
  return (
    <Base {...p}>
      <path d="M6 10v2.25M6 17.75v2.5M12 6.5v2.25M12 14.75v2.5M18 3.75v2M18 11.25v2.5" />
      <rect x="4.25" y="12.25" width="3.5" height="5.5" rx="0.9" fill={f} />
      <rect x="10.25" y="8.75" width="3.5" height="6" rx="0.9" fill={f} />
      <rect x="16.25" y="5.75" width="3.5" height="5.5" rx="0.9" fill={f} />
    </Base>
  )
}

/** Portfolios: an allocation pie with one share drawn out. */
export function PortfoliosIcon({ filled, ...p }: NavIconProps) {
  const f = filled ? 'currentColor' : 'none'
  return (
    <Base {...p}>
      <path d="M10.6 6.15a7.25 7.25 0 1 0 7.25 7.25H10.6Z" fill={f} />
      <path d="M13.35 3.4a7.25 7.25 0 0 1 7.25 7.25h-7.25Z" fill={f} />
    </Base>
  )
}

/** Advisor: a conversation bubble holding the compass sparkle. */
export function AdvisorIcon({ filled, ...p }: NavIconProps) {
  return (
    <Base {...p}>
      <path
        d="M12 3.75c4.56 0 8.25 3.25 8.25 7.25s-3.69 7.25-8.25 7.25c-1.15 0-2.25-.2-3.25-.58L4.5 19.25l1.2-3.4A6.9 6.9 0 0 1 3.75 11c0-4 3.69-7.25 8.25-7.25Z"
        fill={filled ? 'currentColor' : 'none'}
      />
      <path d={sparkle(12, 11, 3.6)} fill={filled ? KNOCK : 'currentColor'} stroke="none" />
    </Base>
  )
}

/** Profile: head and shoulders. */
export function ProfileIcon({ filled, ...p }: NavIconProps) {
  const f = filled ? 'currentColor' : 'none'
  return (
    <Base {...p}>
      <circle cx="12" cy="8.25" r="3.75" fill={f} />
      <path d={`M4.75 20.25c.75-3.6 3.6-5.75 7.25-5.75s6.5 2.15 7.25 5.75${filled ? 'Z' : ''}`} fill={f} />
    </Base>
  )
}

/** Settings: two tuning sliders. */
export function SettingsIcon({ filled, ...p }: NavIconProps) {
  const f = filled ? 'currentColor' : 'none'
  return (
    <Base {...p}>
      <path d="M4 8h2.6M11.4 8H20M4 16h8.6M17.4 16H20" />
      <circle cx="9" cy="8" r="2.4" fill={f} />
      <circle cx="15" cy="16" r="2.4" fill={f} />
    </Base>
  )
}

/** Search: a lens. */
export function SearchIcon(p: NavIconProps) {
  return (
    <Base {...p}>
      <circle cx="10.75" cy="10.75" r="6.25" />
      <path d="m15.4 15.4 4.35 4.35" />
    </Base>
  )
}

/** Conversation history: a dial turning back. */
export function HistoryIcon(p: NavIconProps) {
  return (
    <Base {...p}>
      <path d="M4.75 12a7.5 7.5 0 1 0 2.2-5.3L4.75 8.9" />
      <path d="M4.75 5.25V8.9h3.65M12.25 8.25V12l2.75 1.75" />
    </Base>
  )
}

/** New chat: the advisor's bubble with a plus. */
export function NewChatIcon(p: NavIconProps) {
  return (
    <Base {...p}>
      <path d="M12 3.75c4.56 0 8.25 3.25 8.25 7.25s-3.69 7.25-8.25 7.25c-1.15 0-2.25-.2-3.25-.58L4.5 19.25l1.2-3.4A6.9 6.9 0 0 1 3.75 11c0-4 3.69-7.25 8.25-7.25Z" />
      <path d="M12 8.25v5.5M9.25 11h5.5" />
    </Base>
  )
}

/** Collapse and expand the rail: a panel with the chevron pointing the way it will move. */
export function CollapseIcon(p: NavIconProps) {
  return (
    <Base {...p}>
      <rect x="3.5" y="4.5" width="17" height="15" rx="2.75" />
      <path d="M9.25 4.5v15M15.75 9.5 13.25 12l2.5 2.5" />
    </Base>
  )
}

export function ExpandIcon(p: NavIconProps) {
  return (
    <Base {...p}>
      <rect x="3.5" y="4.5" width="17" height="15" rx="2.75" />
      <path d="M9.25 4.5v15M13.25 9.5l2.5 2.5-2.5 2.5" />
    </Base>
  )
}

/* Intelligence Lab: the same family; the filled state tints the main shape. */
const tint = (filled?: boolean) => (filled ? { fill: 'currentColor', fillOpacity: 0.28 } : {})

export function AgentsIcon({ filled, ...p }: NavIconProps) {
  return (
    <Base {...p}>
      <path d="M8 7.5h8M7.2 9.2l3.6 6.6M16.8 9.2l-3.6 6.6" />
      <circle cx="6" cy="7.5" r="2.3" {...tint(filled)} />
      <circle cx="18" cy="7.5" r="2.3" {...tint(filled)} />
      <circle cx="12" cy="17.8" r="2.3" {...tint(filled)} />
    </Base>
  )
}

export function InspectorIcon({ filled, ...p }: NavIconProps) {
  return (
    <Base {...p}>
      <circle cx="10.5" cy="10.5" r="6" {...tint(filled)} />
      <path d="m15 15 5 5M8 9h5M8 12h3.2" />
    </Base>
  )
}

export function KnowledgeIcon({ filled, ...p }: NavIconProps) {
  return (
    <Base {...p}>
      <path d="M3.5 5.6c2.9-.9 5.8-.6 8.5 1.1 2.7-1.7 5.6-2 8.5-1.1v13c-2.9-.9-5.8-.6-8.5 1.1-2.7-1.7-5.6-2-8.5-1.1Z" {...tint(filled)} />
      <path d="M12 6.7v13" />
    </Base>
  )
}

export function CspIcon({ filled, ...p }: NavIconProps) {
  return (
    <Base {...p}>
      <path d="M7.8 6h8.4M6 7.8v8.4M18 7.8v8.4M7.8 18h8.4M7.3 7.3l9.4 9.4" />
      {[[6, 6], [18, 6], [6, 18], [18, 18]].map(([x, y]) => (
        <circle key={`${x}${y}`} cx={x} cy={y} r="1.9" {...tint(filled)} />
      ))}
    </Base>
  )
}

export function GovernanceIcon({ filled, ...p }: NavIconProps) {
  return (
    <Base {...p}>
      <path d="M12 3.4 19 6v5.6c0 4.3-3 7.6-7 9-4-1.4-7-4.7-7-9V6Z" {...tint(filled)} />
      <path d="m9 12 2.1 2.1L15.2 10" />
    </Base>
  )
}

export function EvaluationIcon({ filled, ...p }: NavIconProps) {
  return (
    <Base {...p}>
      <path d="M9.3 3.5h5.4" />
      <path d="M10.5 3.5v5.2L5.4 18.2a1.6 1.6 0 0 0 1.4 2.3h10.4a1.6 1.6 0 0 0 1.4-2.3l-5.1-9.5V3.5" {...tint(filled)} />
      <path d="M7.6 14.5h8.8" />
    </Base>
  )
}

export function DataIcon({ filled, ...p }: NavIconProps) {
  return (
    <Base {...p}>
      <path d="M5 6v12c0 1.4 3.1 2.5 7 2.5s7-1.1 7-2.5V6" {...tint(filled)} />
      <ellipse cx="12" cy="6" rx="7" ry="2.5" />
      <path d="M5 12c0 1.4 3.1 2.5 7 2.5s7-1.1 7-2.5" />
    </Base>
  )
}

export function SystemIcon({ filled, ...p }: NavIconProps) {
  return (
    <Base {...p}>
      <rect x="3.5" y="5" width="17" height="14" rx="2.5" {...tint(filled)} />
      <path d="M6.5 12.5h2.8l1.6-3.2 2.4 6 1.6-2.8h2.6" />
    </Base>
  )
}

/** Kept for existing imports (onboarding, consultation). */
export const PorticoIcon = HomeIcon
export const AllocationIcon = PortfoliosIcon
export const CompassChatIcon = AdvisorIcon
