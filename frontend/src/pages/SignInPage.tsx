import { RefreshCw } from 'lucide-react'
import { Link } from 'react-router-dom'

import { googleMode, passwordAuth, trustedApi } from '@/api/session'
import { AuthLayout, Divider, GoogleButton } from '@/components/AuthLayout'
import { PasswordForm } from '@/components/PasswordForm'
import { Button, ButtonLink } from '@/components/ui/button'

export function SignInPage({ loading, retry, message }: {
  loading?: boolean
  retry?: () => void
  message?: string
}) {
  return (
    <AuthLayout>
      <div className="space-y-2">
        <h1 className="text-4xl font-bold tracking-tight">Sign in to Unleak</h1>
        <p className="text-muted">{passwordAuth ? 'Use your email or your Google account.' : 'Use your Google account.'}</p>
      </div>
      {message && <p role="alert" className="border-l-4 border-safety-orange pl-3">{message}</p>}
      {!googleMode ? <div className="space-y-4">
          <p>This console is in local mode. To enable Google sign-in, set <code className="break-all">UNLEAK_CONSOLE_AUTH=google</code> in the root .env file, recreate the backend container and restart Vite.</p>
          <ButtonLink to="/">Return to local workspace</ButtonLink>
        </div>
        : loading ? <p role="status">Checking your session…</p>
        : retry ? <Button onClick={retry}><RefreshCw size={16} aria-hidden />Try again</Button>
        : trustedApi && <>
          {passwordAuth && <>
            <PasswordForm />
            <Divider />
          </>}
          <GoogleButton label="Sign in with Google" />
          {passwordAuth ? <>
            <p className="text-sm">New here? <Link to="/create-account" className="font-semibold underline">Create an account</Link></p>
            <p className="text-sm text-muted">Password recovery is not supported.</p>
          </> : <p className="text-sm text-muted">New here? Sign in with Google.</p>}
        </>}
    </AuthLayout>
  )
}
