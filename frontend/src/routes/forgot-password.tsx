import { useQuery } from '@tanstack/react-query'
import { createFileRoute, Link } from '@tanstack/react-router'
import { LoaderCircle } from 'lucide-react'
import type { FormEvent } from 'react'
import { AuthLayout, Field, FormMessage, authMessage, inputCls } from '@/components/auth/auth-layout'
import { Button } from '@/components/ui/button'
import { registrationQuery, useRequestReset } from '@/lib/account'

export const Route = createFileRoute('/forgot-password')({ component: ForgotPage })

function ForgotPage() {
  const info = useQuery(registrationQuery)
  const request = useRequestReset()
  const onSubmit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    request.mutate(String(new FormData(e.currentTarget).get('email') ?? ''))
  }
  const emailReset = info.data?.email_reset
  return (
    <AuthLayout
      title="Reset your password"
      intro={
        emailReset
          ? 'Enter the email of your account. If it exists, we send a link that works once, for one hour.'
          : 'This installation does not send email. Ask your instructor for a reset link; it works once, for one hour.'
      }
      footer={
        <p>
          <Link to="/login" className="font-medium text-accent underline-offset-4 hover:underline">
            Back to sign in
          </Link>
        </p>
      }
    >
      {emailReset === false ? null : request.isSuccess ? (
        <FormMessage tone="success">
          If an account uses that email, a reset link is on its way. Check your inbox and spam folder.
        </FormMessage>
      ) : (
        <form className="space-y-4" onSubmit={onSubmit} noValidate>
          <Field id="email" label="Email">
            <input id="email" name="email" type="email" inputMode="email" autoComplete="username" autoCapitalize="none" spellCheck={false} required className={inputCls} />
          </Field>
          {request.isError ? <FormMessage tone="error">{authMessage(request.error, 'Try again in a moment.')}</FormMessage> : null}
          <Button type="submit" variant="primary" size="lg" className="h-12 w-full sm:h-11" disabled={request.isPending || info.isPending}>
            {request.isPending ? <LoaderCircle aria-hidden className="animate-spin" /> : null}
            Send reset link
          </Button>
        </form>
      )}
    </AuthLayout>
  )
}
