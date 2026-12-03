import { useQuery } from '@tanstack/react-query'
import { createFileRoute, Link, redirect, useNavigate } from '@tanstack/react-router'
import { LoaderCircle } from 'lucide-react'
import { useId, useState, type FormEvent } from 'react'
import { AuthLayout, Field, FormMessage, PasswordInput, authMessage, inputCls } from '@/components/auth/auth-layout'
import { Button } from '@/components/ui/button'
import { MIN_PASSWORD, registrationQuery, useRegister } from '@/lib/account'
import { sessionQuery } from '@/lib/queries'

export const Route = createFileRoute('/register')({
  validateSearch: (search: Record<string, unknown>): { redirect?: string } => ({
    redirect: typeof search.redirect === 'string' ? search.redirect : undefined,
  }),
  beforeLoad: async ({ context }) => {
    const session = await context.queryClient.ensureQueryData(sessionQuery).catch(() => null)
    if (session) throw redirect({ to: '/' })
  },
  component: RegisterPage,
})

function RegisterPage() {
  const info = useQuery(registrationQuery)
  const register = useRegister()
  const navigate = useNavigate()
  const errorId = useId()
  const [localError, setLocalError] = useState<string | null>(null)

  const onSubmit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const f = new FormData(e.currentTarget)
    const password = String(f.get('password') ?? '')
    if (password.length < MIN_PASSWORD) {
      setLocalError(`Use a password of at least ${MIN_PASSWORD} characters. A short sentence works well.`)
      return
    }
    if (password !== String(f.get('confirm') ?? '')) {
      setLocalError('The two passwords are not the same.')
      return
    }
    setLocalError(null)
    register.mutate(
      {
        email: String(f.get('email') ?? ''),
        password,
        display_name: String(f.get('name') ?? ''),
        code: String(f.get('code') ?? ''),
      },
      // New accounts start with the short welcome questionnaire.
      { onSuccess: () => void navigate({ to: '/onboarding', replace: true }) },
    )
  }

  const closed = info.data && !info.data.open
  const error = localError ?? (register.isError ? authMessage(register.error, 'The account could not be created. Try again.') : null)

  return (
    <AuthLayout
      title="Create your account"
      intro="Takes a minute. You will then answer a few questions so Quantara can tailor what it shows you."
      footer={
        <p>
          Already have an account?{' '}
          <Link to="/login" className="font-medium text-accent underline-offset-4 hover:underline">
            Sign in
          </Link>
        </p>
      }
    >
      {closed ? (
        <FormMessage tone="error">New accounts are not being created on this installation. Ask your instructor for access.</FormMessage>
      ) : (
        <form className="space-y-4" onSubmit={onSubmit} noValidate aria-describedby={error ? errorId : undefined}>
          <Field id="name" label="Your name" hint="Shown only to you, on your own screens.">
            <input id="name" name="name" autoComplete="name" maxLength={120} aria-describedby="name-hint" className={inputCls} />
          </Field>
          <Field id="email" label="Email">
            <input id="email" name="email" type="email" inputMode="email" autoComplete="email" autoCapitalize="none" spellCheck={false} required className={inputCls} />
          </Field>
          <Field id="password" label="Password" hint={`At least ${MIN_PASSWORD} characters.`}>
            <PasswordInput id="password" name="password" autoComplete="new-password" describedBy="password-hint" minLength={MIN_PASSWORD} />
          </Field>
          <Field id="confirm" label="Confirm password">
            <PasswordInput id="confirm" name="confirm" autoComplete="new-password" minLength={MIN_PASSWORD} />
          </Field>
          {info.data?.code_required ? (
            <Field id="code" label="Class code" hint="Your instructor gives you this code.">
              <input id="code" name="code" autoComplete="off" autoCapitalize="none" spellCheck={false} required aria-describedby="code-hint" className={inputCls} />
            </Field>
          ) : null}
          {error ? (
            <FormMessage id={errorId} tone="error">
              {error}
            </FormMessage>
          ) : null}
          <Button type="submit" variant="primary" size="lg" className="h-12 w-full sm:h-11" disabled={register.isPending || info.isPending}>
            {register.isPending ? <LoaderCircle aria-hidden className="animate-spin" /> : null}
            {register.isPending ? 'Creating your account…' : 'Create account'}
          </Button>
          <p className="text-caption text-fg-subtle">
            Your portfolios, profile and advisor chats are private to your account. Quantara is for learning; it
            never places trades.
          </p>
        </form>
      )}
    </AuthLayout>
  )
}
