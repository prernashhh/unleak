import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'

import { authRequest, type AuthResult } from '@/api/auth'
import { trustedApi } from '@/api/session'
import { AuthLayout, Divider, GoogleButton } from '@/components/AuthLayout'
import { inputClass, PasswordInput } from '@/components/PasswordForm'
import { Button, ButtonLink } from '@/components/ui/button'

function problem({ status, code }: AuthResult) {
  if (status === 429) return 'Too many attempts. Wait an hour and try again.'
  if (code === 'email_unavailable') return 'New email accounts are unavailable right now. You can sign in with Google.'
  if (code === 'invalid_email') return 'Enter a valid email address.'
  if (code === 'password_too_common') return 'That password is too common. Choose another.'
  if (code === 'password_too_short') return 'Use at least 15 characters.'
  return 'Could not create your account. Please try again.'
}

export function CreateAccountPage() {
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')
  const [sent, setSent] = useState(false)
  const [mismatch, setMismatch] = useState(false)

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (pending) return
    const fields = new FormData(event.currentTarget)
    const password = String(fields.get('password'))
    setError('')
    if (password !== fields.get('confirm')) {
      setMismatch(true)
      event.currentTarget.querySelector<HTMLInputElement>('input[name="confirm"]')?.focus()
      return
    }
    setMismatch(false)
    setPending(true)
    try {
      const result = await authRequest('register', { email: String(fields.get('email')), password })
      if (result.status === 202) setSent(true)
      else setError(problem(result))
    } catch {
      setError('Could not connect. Please try again.')
    }
    setPending(false)
  }

  if (sent) return (
    <AuthLayout>
      <h1 className="text-4xl font-bold tracking-tight">Check your email</h1>
      <p role="status">If this address can be registered, we sent a verification link. It expires in 24 hours.
        You cannot sign in until you verify.</p>
      <p className="text-sm text-muted">Nothing arrived? Check spam, or create the account again for a new link.
        If you already have an account, sign in instead.</p>
      <ButtonLink to="/sign-in">Back to sign in</ButtonLink>
    </AuthLayout>
  )

  return (
    <AuthLayout>
      <div className="space-y-2">
        <h1 className="text-4xl font-bold tracking-tight">Create your account</h1>
        <p className="text-muted">Use your email or your Google account.</p>
      </div>
      {trustedApi && <>
        <p className="border-l-4 border-safety-orange pl-3 text-sm">Password recovery is not supported. If you forget
          this password, you cannot get back into the account. Save it in a password manager.</p>
        <form method="post" onSubmit={submit} aria-busy={pending}
          onInput={() => setMismatch(false)} className="space-y-4 text-sm">
          <label className="block font-semibold">Email
            <input className={inputClass} name="email" type="email" autoComplete="username" maxLength={320} required />
          </label>
          <PasswordInput label="Password" autoComplete="new-password" minLength={15}
            help="Use at least 15 characters. Choose a unique password for Unleak." />
          <PasswordInput label="Confirm password" name="confirm" autoComplete="new-password"
            error={mismatch ? 'The passwords do not match.' : undefined} />
          {error && <p role="alert">{error}</p>}
          <Button type="submit" variant="primary" className="w-full" disabled={pending}>
            {pending ? 'Please wait…' : 'Create account'}
          </Button>
        </form>
        <Divider />
        <GoogleButton label="Sign up with Google" />
      </>}
      <p className="text-sm">Already have an account? <Link to="/sign-in" className="font-semibold underline">Sign in</Link></p>
    </AuthLayout>
  )
}
