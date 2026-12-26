import { useEffect, useState, type FormEvent } from 'react'

import { authRequest } from '@/api/auth'
import { AuthLayout } from '@/components/AuthLayout'
import { PasswordInput } from '@/components/PasswordForm'
import { Button, ButtonLink } from '@/components/ui/button'

export function VerifyEmailPage() {
  // Held in memory only. The fragment never reaches a server.
  const [token] = useState(() => new URLSearchParams(window.location.hash.slice(1)).get('token'))
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')
  const [verified, setVerified] = useState(false)

  useEffect(() => {
    if (window.location.hash) window.history.replaceState(window.history.state, '', window.location.pathname)
  }, [])

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!token || pending) return
    const password = String(new FormData(event.currentTarget).get('password'))
    setPending(true)
    setError('')
    try {
      const { status } = await authRequest('verify-email', { token, password })
      if (status === 204) setVerified(true)
      else setError(status === 429 ? 'Too many attempts. Wait 15 minutes and try again.'
        : status === 400 ? 'Could not verify. Check the password you chose at sign-up. Links expire after 24 hours and work once.'
        : 'Verification is unavailable. Please try again.')
    } catch {
      setError('Could not connect. Please try again.')
    }
    setPending(false)
  }

  return (
    <AuthLayout>
      <h1 className="text-4xl font-bold tracking-tight">{verified ? 'Email verified' : 'Verify your email'}</h1>
      {verified ? <>
        <p role="status">Your account is ready. Sign in with your email and password.</p>
        <ButtonLink to="/sign-in">Sign in</ButtonLink>
      </> : !token ? <>
        <p role="alert">Open the verification link from your email. If you reloaded this page, open the link again.</p>
        <ButtonLink to="/sign-in">Back to sign in</ButtonLink>
      </> : <>
        <p className="text-muted">Enter the password you chose when you created the account.</p>
        <form method="post" onSubmit={submit} className="space-y-4 text-sm">
          <PasswordInput label="Password" autoComplete="current-password" />
          {error && <p role="alert">{error}</p>}
          <Button type="submit" variant="primary" className="w-full" disabled={pending}>
            {pending ? 'Please wait…' : 'Verify email'}
          </Button>
        </form>
        <ButtonLink to="/sign-in">Back to sign in</ButtonLink>
      </>}
    </AuthLayout>
  )
}
