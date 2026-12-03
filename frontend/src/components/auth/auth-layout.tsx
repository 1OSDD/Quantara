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
        <Link to="/welcome" className="flex w-fit items-center gap-2.5 rounded-md" aria-label="Quantara, about">
          <QuantaraMark title="" />
          <span className="font-display text-[1.6rem] leading-none text-fg">Quantara</span>
        </Link>
        <div className="mx-auto flex w-full max-w-sm flex-1 flex-col justify-center py-10">
          <h1 className="font-display text-[2.5rem] leading-none text-fg sm:text-[2.75rem]">{title}</h1>
          {intro ? <div className="mt-2 text-body-sm text-fg-muted">{intro}</div> : null}
          <div className="mt-8">{children}</div>
          {footer ? <div className="mt-6 space-y-2 text-dense text-fg-muted">{footer}</div> : null}
        </div>
        <p className="text-caption text-fg-subtle">
          Academic decision-support system (ICS 487). Not investment advice; no trades are executed.
        </p>
      </main>
      <aside aria-hidden className="relative hidden overflow-hidden border-l border-line bg-surface-2/40 lg:block">
        <AuthCover />
      </aside>
    </div>
  )
}

/** Editorial cover after the presentation's title slide; the engraving is decorative (public domain, see /art/CREDITS.json). */
export function AuthCover() {
  return (
    <div className="absolute inset-0 flex flex-col p-12 xl:p-16">
      <p className="font-display text-[5.5rem] leading-[0.94] text-fg xl:text-[7rem]">Quantara</p>
      <p className="mt-3 font-display text-[1.9rem] leading-tight text-accent">Intelligent Investment Decision Support</p>
      <ol className="mt-10 max-w-lg border-t border-rule">
        {[
          ['Every number has a source.', 'Prices, dates and freshness are shown, never invented.'],
          ['The engines calculate; the AI explains.', 'Language models never compute the figures.'],
          ['You decide.', 'Every change is a proposal you approve. No trades are ever placed.'],
        ].map(([t, d], i) => (
          <li key={t} className="flex gap-4 border-b border-rule py-4">
            <span className="figure pt-1 text-caption text-accent">0{i + 1}</span>
            <span>
              <span className="block text-body-sm font-semibold text-fg">{t}</span>
              <span className="block text-dense text-fg-muted">{d}</span>
            </span>
          </li>
        ))}
      </ol>
      <img src="/art/storm.webp" alt="" className="engraving absolute right-0 bottom-0 left-0 h-[38%] w-full object-cover object-top" />
    </div>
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
