import { createFileRoute, Link, useNavigate } from '@tanstack/react-router'
import { LoaderCircle } from 'lucide-react'
import { useEffect, useState, type FormEvent } from 'react'
import { AuthLayout, Field, FormMessage, PasswordInput, authMessage } from '@/components/auth/auth-layout'
import { Button } from '@/components/ui/button'
import { MIN_PASSWORD, useConfirmReset } from '@/lib/account'

export const Route = createFileRoute('/reset-password')({
  validateSearch: (search: Record<string, unknown>): { token?: string } => ({
    token: typeof search.token === 'string' ? search.token : undefined,
  }),
  component: ResetPage,
})

function ResetPage() {
  const { token: fromUrl } = Route.useSearch()
  const navigate = useNavigate()
  const confirm = useConfirmReset()
  const [token] = useState(fromUrl ?? '')
  const [localError, setLocalError] = useState<string | null>(null)

  // Remove the single-use token from the address bar and history as soon as it is read.
  useEffect(() => {
    if (fromUrl) window.history.replaceState(null, '', '/reset-password')
  }, [fromUrl])

  const onSubmit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const f = new FormData(e.currentTarget)
    const pw = String(f.get('password') ?? '')
    if (pw.length < MIN_PASSWORD) return setLocalError(`Use a password of at least ${MIN_PASSWORD} characters.`)
    if (pw !== String(f.get('confirm') ?? '')) return setLocalError('The two passwords are not the same.')
    setLocalError(null)
    confirm.mutate({ token, new_password: pw }, { onSuccess: () => void navigate({ to: '/login', search: { reset: true }, replace: true }) })
  }

  const error = localError ?? (confirm.isError ? authMessage(confirm.error, 'The password could not be changed.') : null)
  return (
    <AuthLayout
      title="Choose a new password"
      intro="After this, every device signed in to your account is signed out."
      footer={
        <p>
          <Link to="/forgot-password" className="font-medium text-accent underline-offset-4 hover:underline">
            Need a new link?
          </Link>
        </p>
      }
    >
      {!token ? (
        <FormMessage tone="error">This page needs the link from your reset message. Open the link again, or ask for a new one.</FormMessage>
      ) : (
        <form className="space-y-4" onSubmit={onSubmit} noValidate>
          <Field id="password" label="New password" hint={`At least ${MIN_PASSWORD} characters.`}>
            <PasswordInput id="password" name="password" autoComplete="new-password" describedBy="password-hint" minLength={MIN_PASSWORD} />
          </Field>
          <Field id="confirm" label="Confirm new password">
            <PasswordInput id="confirm" name="confirm" autoComplete="new-password" minLength={MIN_PASSWORD} />
          </Field>
          {error ? <FormMessage tone="error">{error}</FormMessage> : null}
          <Button type="submit" variant="primary" size="lg" className="h-12 w-full sm:h-11" disabled={confirm.isPending}>
            {confirm.isPending ? <LoaderCircle aria-hidden className="animate-spin" /> : null}
            Save new password
          </Button>
        </form>
      )}
    </AuthLayout>
  )
}
