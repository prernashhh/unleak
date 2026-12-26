import { RefreshCw } from 'lucide-react'
import { useState } from 'react'

import { API_BASE_URL } from '@/api/health'
import { googleMode, trustedApi } from '@/api/session'
import { GuardianMascot } from '@/components/GuardianMascot'
import { PasswordForm } from '@/components/PasswordForm'
import { ThemeToggle } from '@/components/ThemeToggle'
import { Button, ButtonLink } from '@/components/ui/button'

function GoogleMark() {
  return (
    <span className="grid size-6 place-items-center rounded-full bg-white">
      <svg aria-hidden="true" viewBox="0 0 48 48" width="16" height="16">
        <path fill="#EA4335" d="M24 9.5c3.5 0 6.7 1.2 9.2 3.6l6.9-6.9C35.9 2.4 30.5 0 24 0 14.6 0 6.5 5.4 2.6 13.2l8 6.2C12.4 13.7 17.7 9.5 24 9.5z" />
        <path fill="#4285F4" d="M47 24.5c0-1.6-.1-3.1-.4-4.5H24v9h12.9c-.6 3-2.3 5.5-4.8 7.2l7.7 6C44.4 38 47 31.8 47 24.5z" />
        <path fill="#FBBC05" d="M10.5 28.6c-.5-1.4-.8-3-.8-4.6s.3-3.2.8-4.6l-8-6.2C.9 16.5 0 20.1 0 24s.9 7.5 2.6 10.8l7.9-6.2z" />
        <path fill="#34A853" d="M24 48c6.5 0 11.9-2.1 15.9-5.8l-7.7-6c-2.2 1.4-4.9 2.3-8.2 2.3-6.3 0-11.6-4.2-13.5-9.9l-8 6.2C6.5 42.6 14.6 48 24 48z" />
      </svg>
    </span>
  )
}

export function SignInPage({ loading, retry, message }: {
  loading?: boolean
  retry?: () => void
  message?: string
}) {
  const [leaving, setLeaving] = useState(false)
  return (
    <main className="shell isolate flex min-h-dvh flex-col py-6">
      <svg aria-hidden="true" className="pointer-events-none fixed inset-0 -z-10 h-full w-full"
        viewBox="0 0 1440 900" preserveAspectRatio="none" fill="none" strokeLinecap="round">
        {[
          'M-20 250 H150 Q180 250 200 230 L295 135 Q315 115 345 115 H1050 Q1080 115 1100 135 L1180 215 Q1200 235 1230 235 H1460',
          'M1460 680 H1270 Q1240 680 1220 700 L1120 800 Q1100 820 1070 820 H500 Q470 820 450 800 L340 690 Q320 670 290 670 H-20',
          'M-20 510 H550 Q580 510 600 490 L690 400 Q710 380 740 380 H1460',
        ].map((d, index) => <g key={d}>
          <path d={d} className="stroke-line" strokeWidth="1.5" />
          <path d={d} pathLength="1000" strokeWidth="6" strokeDasharray="16 1040"
            className={['stroke-electric-lime', 'stroke-ice-blue', 'stroke-safety-orange'][index] + ' login-packet'}
            style={{ animationDelay: '-' + (index * 3 + 1) + 's' }} />
        </g>)}
      </svg>
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2 font-display text-3xl font-bold tracking-tight">
          <img src="/favicon.svg" alt="" width="36" height="38" />Unleak
        </div>
        <ThemeToggle />
      </div>
      <div className="flex flex-1 items-center py-8 sm:py-10">
      <section className="page-enter surface mx-auto grid w-full max-w-5xl overflow-hidden rounded-[2rem] shadow-2xl shadow-forest/15 md:grid-cols-2">
        <div className="order-last flex flex-col items-center justify-center bg-forest px-6 py-8 text-white sm:p-10 md:order-first">
          <div className="relative w-52 sm:w-full sm:max-w-sm">
            <GuardianMascot />
          </div>
          <p className="mt-2 font-display text-3xl font-bold tracking-tight sm:text-4xl">
            Think freely.<br /><span className="text-electric-lime">Share safely.</span>
          </p>
        </div>
        <div className="mx-auto w-full max-w-md space-y-5 self-center p-6 sm:p-10">
          <div className="space-y-2">
            <h1 className="text-4xl font-bold tracking-tight">Sign in to Unleak</h1>
            <p className="text-muted">Use your email or your Google account.</p>
          </div>
          {message && <p role="alert" className="border-l-4 border-safety-orange pl-3">{message}</p>}
          {!googleMode ? <div className="space-y-4">
              <p>This console is in local mode. To enable Google sign-in, set <code className="break-all">SIEVE_CONSOLE_AUTH=google</code> in the root .env file, recreate the backend container and restart Vite.</p>
              <ButtonLink to="/">Return to local workspace</ButtonLink>
            </div>
            : loading ? <p role="status">Checking your session…</p>
            : retry ? <Button onClick={retry}><RefreshCw size={16} aria-hidden />Try again</Button>
            : trustedApi && <>
              <PasswordForm />
              <div className="flex items-center gap-4 text-sm text-muted"><hr className="flex-1 border-line" />or<hr className="flex-1 border-line" /></div>
              <form method="post" action={API_BASE_URL + '/api/v1/auth/google/start'}
                onSubmit={() => setLeaving(true)}>
                <Button type="submit" className="w-full" disabled={leaving}>
                  <GoogleMark />{leaving ? 'Opening Google…' : 'Sign in with Google'}
                </Button>
              </form>
              <p className="text-sm text-muted">New here? Sign in with Google. Password recovery is not currently supported.</p>
            </>}
        </div>
      </section>
      </div>
    </main>
  )
}
