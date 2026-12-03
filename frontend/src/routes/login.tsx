import { createFileRoute, Link, redirect, useNavigate } from '@tanstack/react-router'
import { LoaderCircle } from 'lucide-react'
import { useId, type FormEvent } from 'react'
import { AuthLayout, Field, FormMessage, PasswordInput, authMessage, inputCls } from '@/components/auth/auth-layout'
import { Button } from '@/components/ui/button'
import { safeRedirect } from '@/lib/account'
import { sessionQuery, useLogin } from '@/lib/queries'

interface LoginSearch {
  redirect?: string
  reset?: boolean
}

export const Route = createFileRoute('/login')({
  validateSearch: (search: Record<string, unknown>): LoginSearch => ({
    redirect: typeof search.redirect === 'string' ? search.redirect : undefined,
    reset: search.reset === true || search.reset === 'true' ? true : undefined,
  }),
  beforeLoad: async ({ context, search }) => {
    const session = await context.queryClient.ensureQueryData(sessionQuery).catch(() => null)
    if (session) throw redirect({ href: safeRedirect(search.redirect) })
  },
  component: LoginPage,
})

function LoginPage() {
  const { redirect: target, reset } = Route.useSearch()
  const navigate = useNavigate()
  const login = useLogin()
  const errorId = useId()

  const onSubmit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const form = new FormData(e.currentTarget)
    login.mutate(
      { email: String(form.get('email') ?? ''), password: String(form.get('password') ?? '') },
      { onSuccess: () => void navigate({ href: safeRedirect(target), replace: true }) },
    )
  }

  return (
    <AuthLayout
      title="Sign in"
      intro="Build a portfolio, understand its risks and make better-informed decisions."
      footer={
        <>
          <p>
            New to Quantara?{' '}
            <Link to="/register" search={{ redirect: target }} className="font-medium text-accent underline-offset-4 hover:underline">
              Create an account
            </Link>
          </p>
          <p>
            <Link to="/forgot-password" className="font-medium text-accent underline-offset-4 hover:underline">
              Forgot your password?
            </Link>
          </p>
        </>
      }
    >
      <form className="space-y-4" onSubmit={onSubmit} noValidate aria-describedby={login.isError ? errorId : undefined}>
        {reset ? <FormMessage tone="success">Your password was changed. Sign in with the new one.</FormMessage> : null}
        <Field id="email" label="Email">
          <input id="email" name="email" type="email" inputMode="email" autoComplete="username" autoCapitalize="none" spellCheck={false} required className={inputCls} />
        </Field>
        <Field id="password" label="Password">
          <PasswordInput id="password" name="password" autoComplete="current-password" />
        </Field>
        {login.isError ? (
          <FormMessage id={errorId} tone="error">
            {authMessage(login.error, 'Sign-in failed. Try again.')}
          </FormMessage>
        ) : null}
        <Button type="submit" variant="primary" size="lg" className="h-12 w-full sm:h-11" disabled={login.isPending}>
          {login.isPending ? <LoaderCircle aria-hidden className="animate-spin" /> : null}
          {login.isPending ? 'Signing in…' : 'Sign in'}
        </Button>
      </form>
    </AuthLayout>
  )
}
