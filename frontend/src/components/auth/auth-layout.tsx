import { Link } from '@tanstack/react-router'
import { CircleAlert, CircleCheck, Eye, EyeOff } from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { QuantaraMark } from '@/components/brand/mark'
import { ApiError } from '@/lib/api/client'
import { cn } from '@/lib/cn'

/** Inputs are 16px on phones, so iOS never zooms the page when a field is focused. */
export const inputCls =
  'h-12 w-full rounded-[var(--radius-control)] border border-line-strong/60 bg-surface px-3 text-base text-fg outline-none transition-colors placeholder:text-fg-subtle hover:border-line-strong focus:border-accent focus:ring-2 focus:ring-accent/25 sm:h-11'

export function AuthLayout({ title, intro, children, footer }: { title: string; intro?: ReactNode; children: ReactNode; footer?: ReactNode }) {
  return (
    <div className="grid min-h-dvh bg-canvas lg:grid-cols-[minmax(0,1fr)_minmax(0,1.05fr)]">
      <main className="flex flex-col px-5 pt-[max(1.5rem,env(safe-area-inset-top))] pb-[max(1.5rem,env(safe-area-inset-bottom))] sm:px-12 sm:py-8">
        {/* Below lg the cover is hidden, so the navy frame becomes a band at the top: the same
            frame as the app header and onboarding, which makes the entry pages read as one journey. */}
        <header className="-mx-5 -mt-[max(1.5rem,env(safe-area-inset-top))] bg-frame px-5 pt-[max(1.25rem,env(safe-area-inset-top))] pb-6 text-frame-fg sm:-mx-12 sm:-mt-8 sm:px-12 sm:pt-6 lg:m-0 lg:bg-transparent lg:p-0 lg:text-fg">
          <Link to="/welcome" className="flex w-fit items-center gap-2.5 rounded-md" aria-label="Quantara, about">
            <QuantaraMark title="" className="text-white lg:text-accent dark:lg:text-white" />
            <span className="font-display text-[1.6rem] leading-none text-white lg:text-fg">Quantara</span>
          </Link>
          <p className="mt-3 font-display text-[1.25rem] leading-tight text-frame-accent italic lg:hidden">
            Intelligent investment decision support
          </p>
        </header>
        <div className="mx-auto flex w-full max-w-sm flex-1 flex-col pt-10 pb-12 lg:justify-center lg:py-10">
          <h1 className="font-display text-[2.5rem] leading-none text-fg sm:text-[2.75rem]">{title}</h1>
          {intro ? <div className="mt-2 text-body-sm text-fg-muted">{intro}</div> : null}
          <div className="mt-8">{children}</div>
          {footer ? <div className="mt-6 space-y-2 text-dense text-fg-muted">{footer}</div> : null}
        </div>
        <p className="text-caption text-fg-subtle">
          <Link to="/about" className="underline underline-offset-2 hover:text-fg">
            About Quantara
          </Link>
        </p>
      </main>
      <aside aria-hidden className="relative hidden min-h-dvh flex-col overflow-hidden bg-frame text-frame-fg lg:flex">
        <AuthCover />
      </aside>
    </div>
  )
}

/** Cover panel on the navy frame. The text sits above the engraving in normal flow, so the art
 * only ever fills the space left below it (public-domain engraving, see /art/CREDITS.json). */
export function AuthCover() {
  return (
    <>
      <div className="px-12 pt-20 xl:px-16 xl:pt-24">
        <p className="font-display text-[4.5rem] leading-[0.92] text-white xl:text-[5.75rem]">Quantara</p>
        <p className="mt-3 font-display text-[1.6rem] leading-tight text-frame-accent italic">Intelligent investment decision support</p>
        <ol className="mt-10 max-w-lg border-t border-frame-muted/25">
          {[
            ['Every number has a source.', 'Prices carry their provider and date, and nothing is invented.'],
            ['Answers you can check.', 'The advisor explains figures; it never makes them up.'],
            ['You decide.', 'Every change waits for your approval.'],
          ].map(([t, d], i) => (
            <li key={t} className="grid grid-cols-[2rem_minmax(0,1fr)] gap-3 border-b border-frame-muted/25 py-4">
              <span className="font-display text-[1.4rem] leading-none text-frame-accent">{i + 1}</span>
              <span>
                <span className="block text-body-sm font-semibold">{t}</span>
                <span className="block text-dense text-frame-muted">{d}</span>
              </span>
            </li>
          ))}
        </ol>
      </div>
      <div className="relative mt-10 min-h-[7rem] flex-1">
        <img src="/art/storm.webp" alt="" className="engraving-frame absolute inset-0 size-full object-cover object-[50%_20%]" />
        <span className="absolute inset-x-0 top-0 h-16 bg-gradient-to-b from-frame to-transparent" />
      </div>
    </>
  )
}

export function Field({ id, label, hint, children }: { id: string; label: string; hint?: string; children: ReactNode }) {
  return (
    <div className="space-y-1.5">
      <label htmlFor={id} className="text-dense font-medium text-fg">
        {label}
      </label>
      {children}
      {hint ? (
        <p id={`${id}-hint`} className="text-caption text-fg-subtle">
          {hint}
        </p>
      ) : null}
    </div>
  )
}

export function PasswordInput({
  id,
  name,
  autoComplete,
  describedBy,
  minLength,
}: {
  id: string
  name: string
  autoComplete: 'current-password' | 'new-password'
  describedBy?: string
  minLength?: number
}) {
  const [show, setShow] = useState(false)
  return (
    <div className="relative">
      <input
        id={id}
        name={name}
        type={show ? 'text' : 'password'}
        autoComplete={autoComplete}
        required
        minLength={minLength}
        aria-describedby={describedBy}
        className={`${inputCls} pr-12`}
      />
      <button
        type="button"
        onClick={() => setShow((s) => !s)}
        className="absolute inset-y-0 right-0 flex w-12 items-center justify-center rounded-r-[var(--radius-control)] text-fg-muted hover:text-fg"
        aria-label={show ? 'Hide password' : 'Show password'}
        aria-pressed={show}
      >
        {show ? <EyeOff aria-hidden className="size-4" /> : <Eye aria-hidden className="size-4" />}
      </button>
    </div>
  )
}

export function FormMessage({ id, tone, children }: { id?: string; tone: 'error' | 'success'; children: ReactNode }) {
  const Icon = tone === 'error' ? CircleAlert : CircleCheck
  return (
    <p
      id={id}
      role={tone === 'error' ? 'alert' : 'status'}
      className={cn(
        'flex items-start gap-2 rounded-[var(--radius-control)] border border-line bg-surface px-3 py-2.5 text-dense',
        tone === 'error' ? 'text-negative' : 'text-positive',
      )}
    >
      <Icon aria-hidden className="mt-0.5 size-4 shrink-0" />
      <span className="text-fg">{children}</span>
    </p>
  )
}

/** Plain-language message for an auth API error. */
export function authMessage(err: unknown, fallback: string): string {
  if (!(err instanceof ApiError)) return fallback
  if (err.status === 0) return 'Cannot reach the Quantara server. Check your connection and try again.'
  if (err.code === 'GOV_LOGIN_THROTTLED') return err.message || 'Too many attempts. Wait a few minutes before trying again.'
  if (err.code === 'GOV_LOGIN_FAILED') return 'Email or password is incorrect.'
  if (err.status === 422) return 'Check the highlighted fields and try again.'
  return err.message || fallback
}
