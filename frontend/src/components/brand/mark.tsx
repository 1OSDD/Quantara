import { cn } from '@/lib/cn'

/** Quantara compass mark (presentation/redesign/Quantara_Final.html, symbol #mark). */
export function QuantaraMark({ className, title = 'Quantara' }: { className?: string; title?: string }) {
  return (
    <svg
      viewBox="0 0 48 48"
      className={cn('size-7 text-accent', className)}
      {...(title ? { role: 'img', 'aria-label': title } : { 'aria-hidden': true })}
    >
      <circle cx="24" cy="24" r="22.5" fill="none" stroke="currentColor" strokeWidth="1.1" />
      <circle cx="24" cy="24" r="17" fill="none" stroke="currentColor" strokeWidth=".6" opacity=".6" />
      <path d="M24 3.5 L26.6 21.4 L44.5 24 L26.6 26.6 L24 44.5 L21.4 26.6 L3.5 24 L21.4 21.4 Z" fill="currentColor" />
      <path
        d="M24 24 L33.5 14.5 M24 24 L14.5 14.5 M24 24 L33.5 33.5 M24 24 L14.5 33.5"
        stroke="currentColor"
        strokeWidth=".9"
      />
    </svg>
  )
}

export function Wordmark({ className }: { className?: string }) {
  return (
    <span className={cn('flex items-center gap-2.5', className)}>
      <QuantaraMark />
      <span className="font-display text-[1.6rem] tracking-[0.01em] text-fg">Quantara</span>
    </span>
  )
}
