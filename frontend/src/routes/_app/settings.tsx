import { useQuery } from '@tanstack/react-query'
import { Link, createFileRoute } from '@tanstack/react-router'
import { Laptop, Moon, Sun } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Button } from '@/components/ui/button'
import { PageHeader } from '@/components/states/states'
import { Field as AuthField, FormMessage, PasswordInput, authMessage } from '@/components/auth/auth-layout'
import { InstallGuide } from '@/components/shell/pwa'
import { MIN_PASSWORD, useChangePassword } from '@/lib/account'
import { Field, Panel, PanelHeader } from '@/components/ui/primitives'
import { cn } from '@/lib/cn'
import { isLabUser } from '@/lib/access'
import { systemInfoQuery } from '@/lib/queries'
import { type ThemePreference } from '@/lib/theme'
import { useThemeChoice } from '@/lib/theme-sync'

export const Route = createFileRoute('/_app/settings')({
  component: SettingsPage,
})

const OPTIONS: Array<{ value: ThemePreference; label: string; icon: typeof Sun; help: string }> = [
  { value: 'light', label: 'Light', icon: Sun, help: 'Bright, low-glare neutrals' },
  { value: 'dark', label: 'Dark', icon: Moon, help: 'Midnight navy surfaces for long sessions' },
  { value: 'system', label: 'System', icon: Laptop, help: 'Follow the operating system' },
]

function ThemeSwatch({ theme }: { theme: 'light' | 'dark' }) {
  return (
    <div data-theme={theme} className="pointer-events-none overflow-hidden rounded-md border border-line bg-canvas" aria-hidden>
      <div className="flex h-16">
        <div className="w-1/4 border-r border-line bg-surface p-1.5">
          <div className="mb-1 h-1.5 w-3/4 rounded bg-accent" />
          <div className="mb-1 h-1 w-2/3 rounded bg-surface-2" />
          <div className="h-1 w-1/2 rounded bg-surface-2" />
        </div>
        <div className="flex-1 space-y-1.5 p-2">
          <div className="h-1.5 w-1/2 rounded bg-fg/70" />
          <div className="h-6 rounded border border-line bg-surface" />
        </div>
      </div>
    </div>
  )
}

function SettingsPage() {
  const { session } = Route.useRouteContext()
  const { preference, choose: setPreference } = useThemeChoice()
  const info = useQuery(systemInfoQuery)
  const technical = isLabUser(session)
  return (
    <>
      <PageHeader title="Settings" description="Appearance and account." />
      <div className="grid gap-4 lg:grid-cols-2">
        <Panel aria-labelledby="appearance-h" className="lg:col-span-2">
          <PanelHeader id="appearance-h" title="Appearance" description="Light and dark are equal citizens. Your choice follows your account to every device." />
          <fieldset className="p-5">
            <legend className="sr-only">Theme</legend>
            <div className="grid gap-3 sm:grid-cols-3">
              {OPTIONS.map((o) => {
                const checked = preference === o.value
                return (
                  <label
                    key={o.value}
                    className={cn(
                      'cursor-pointer rounded-[var(--radius-panel)] border p-3 transition-colors has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-accent',
                      checked ? 'border-accent bg-accent-weak/40' : 'border-line hover:border-line-strong',
                    )}
                  >
                    <input
                      type="radio"
                      name="theme"
                      value={o.value}
                      checked={checked}
                      onChange={() => setPreference(o.value)}
                      className="sr-only"
                    />
                    {o.value === 'system' ? (
                      <div className="grid grid-cols-2 gap-1.5">
                        <ThemeSwatch theme="light" />
                        <ThemeSwatch theme="dark" />
                      </div>
                    ) : (
                      <ThemeSwatch theme={o.value} />
                    )}
                    <div className="mt-3 flex items-center gap-2">
                      <o.icon aria-hidden className={cn('size-4', checked ? 'text-accent' : 'text-fg-muted')} />
                      <span className="text-body-sm font-medium text-fg">{o.label}</span>
                      {checked ? <span className="ml-auto text-caption text-accent">Selected</span> : null}
                    </div>
                    <p className="mt-0.5 text-dense text-fg-muted">{o.help}</p>
                  </label>
                )
              })}
            </div>
          </fieldset>
        </Panel>

        <Panel aria-labelledby="account-h">
          <PanelHeader id="account-h" title="Account" />
          <dl className="divide-y divide-line px-5 py-1">
            <Field label="Name">{session.user.display_name || '—'}</Field>
            <Field label="Email">{session.user.email}</Field>
            {technical ? (
              <>
                <Field label="Roles">{session.user.roles.join(', ')}</Field>
                <Field label="Pseudonym in records" mono>
                  {session.user.pseudonym_id}
                </Field>
              </>
            ) : null}
          </dl>
          <p className="border-t border-line px-5 py-3 text-caption text-fg-muted">
            Your decisions are recorded under a pseudonym, not your name or email.
          </p>
        </Panel>

        <Panel aria-labelledby="password-h">
          <PanelHeader id="password-h" title="Password" description="Changing it signs out your other devices." />
          <div className="px-5 py-4">
            <ChangePassword />
          </div>
        </Panel>

        <Panel aria-labelledby="install-h">
          <PanelHeader id="install-h" title="Install on your phone or computer" />
          <div className="px-5 py-4">
            <InstallGuide />
          </div>
        </Panel>

        <Panel aria-labelledby="about-h">
          <PanelHeader id="about-h" title="About this build" />
          <dl className="divide-y divide-line px-5 py-1">
            <Field label="Version" mono>
              {info.data?.version ?? '—'}
            </Field>
            {technical ? (
              <Field label="Environment" mono>
                {info.data?.environment ?? '—'}
              </Field>
            ) : null}
            <Field label="Advisor">{info.data ? (info.data.copilot_enabled ? 'Available' : 'Not set up') : '—'}</Field>
          </dl>
          <p className="border-t border-line px-5 py-3 text-caption text-fg-muted">
            Quantara supports your decisions; it is not investment advice and it never places trades.{' '}
            <Link to="/credits" className="text-accent underline underline-offset-2 hover:no-underline">
              Logo credits
            </Link>
          </p>
        </Panel>
      </div>
    </>
  )
}

function ChangePassword() {
  const change = useChangePassword()
  const [error, setError] = useState<string | null>(null)
  const onSubmit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const form = e.currentTarget
    const f = new FormData(form)
    const next = String(f.get('new') ?? '')
    if (next.length < MIN_PASSWORD) return setError(`Use at least ${MIN_PASSWORD} characters.`)
    if (next !== String(f.get('confirm') ?? '')) return setError('The two new passwords are not the same.')
    setError(null)
    change.mutate({ current_password: String(f.get('current') ?? ''), new_password: next }, { onSuccess: () => form.reset() })
  }
  const message = error ?? (change.isError ? authMessage(change.error, 'The password was not changed.') : null)
  return (
    <form className="max-w-sm space-y-3" onSubmit={onSubmit} noValidate>
      <AuthField id="pw-current" label="Current password">
        <PasswordInput id="pw-current" name="current" autoComplete="current-password" />
      </AuthField>
      <AuthField id="pw-new" label="New password" hint={`At least ${MIN_PASSWORD} characters.`}>
        <PasswordInput id="pw-new" name="new" autoComplete="new-password" describedBy="pw-new-hint" />
      </AuthField>
      <AuthField id="pw-confirm" label="Confirm new password">
        <PasswordInput id="pw-confirm" name="confirm" autoComplete="new-password" />
      </AuthField>
      {message ? <FormMessage tone="error">{message}</FormMessage> : null}
      {change.isSuccess ? <FormMessage tone="success">Password changed. Your other devices are signed out.</FormMessage> : null}
      <Button type="submit" variant="primary" disabled={change.isPending}>
        Change password
      </Button>
    </form>
  )
}
