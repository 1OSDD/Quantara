import type { SVGProps } from 'react'

/** Custom navigation icons drawn on Lucide's 24px grid with round caps and joins, so they sit
 * in the same family as the Lucide icons used elsewhere. Motifs follow the brand: the classical
 * portico of the engravings and the four-point star of the compass mark. */
export type NavIconProps = Omit<SVGProps<SVGSVGElement>, 'ref'> & { strokeWidth?: number | string }

function Base({ strokeWidth = 1.6, children, ...props }: NavIconProps & { children: React.ReactNode }) {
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

/** Home: a portico (pediment, four columns, steps). */
export function PorticoIcon(props: NavIconProps) {
  return (
    <Base {...props}>
      <path d="M3 9.5 12 4l9 5.5" />
      <path d="M3.5 9.5h17" />
      <path d="M6 12v6M10 12v6M14 12v6M18 12v6" />
      <path d="M4.5 18.5h15M3 21h18" />
    </Base>
  )
}

/** Portfolios: an allocation ring in three unequal parts. */
export function AllocationIcon(props: NavIconProps) {
  return (
    <Base {...props}>
      <circle cx="12" cy="12" r="8.5" />
      <path d="M12 3.5V12l7.4 4.2" />
      <path d="M12 12 4.9 16.6" />
      <circle cx="12" cy="12" r="3.2" />
    </Base>
  )
}

/** Advisor: a speech bubble holding the compass star. */
export function CompassChatIcon(props: NavIconProps) {
  return (
    <Base {...props}>
      <path d="M20.5 11.5a8.5 7.5 0 0 1-12.2 6.8L4 19.5l1.3-3.6A8.5 7.5 0 1 1 20.5 11.5Z" />
      <path d="m12 7.2 1 3.3 3.3 1-3.3 1-1 3.3-1-3.3-3.3-1 3.3-1Z" fill="currentColor" stroke="none" />
    </Base>
  )
}
