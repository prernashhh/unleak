import { Eye, EyeOff } from 'lucide-react'
import { useState, type FormEvent } from 'react'

import { API_BASE_URL } from '@/api/health'
import { consoleFetch, trustedApi } from '@/api/session'
import { Button } from '@/components/ui/button'

export function PasswordForm({ enroll = false }: { enroll?: boolean }) {
  const [visible, setVisible] = useState(false)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')
  const [saved, setSaved] = useState(false)
  const [verify, setVerify] = useState(false)

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!trustedApi || pending) return
    const form = event.currentTarget
    const fields = new FormData(form)
    setPending(true)
    setError('')
    try {
      const options = {
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(Object.fromEntries(fields)),
      }
      const result = enroll
        ? await consoleFetch('auth/password', { ...options, method: 'PUT' })
        : await fetch(API_BASE_URL + '/api/v1/auth/password', {
          ...options, method: 'POST', credentials: 'include', cache: 'no-store', redirect: 'error',
        })
      if (result.status === 204) {
        form.reset()
        if (enroll) setSaved(true)
        else window.location.replace('/overview')
      } else if (enroll && result.status === 403) {
        setVerify(true)
      } else if (result.status === 429) {
        setError('Please wait before trying again.')
      } else if (enroll) {
        setError('Could not save your password. Use at least 15 characters.')
      } else {
        setError('Could not sign in. Check your details or use Google to access your account.')
      }
    } catch {
      setError('Could not connect. Please try again.')
    } finally {
      setPending(false)
    }
  }

  if (saved) return <p role="status">Password saved. Other sessions have been signed out.</p>
  if (verify) return <form method="post" action={API_BASE_URL + '/api/v1/auth/google/start'} className="space-y-3">
    <p>Verify with Google, then open Account and set your password within 10 minutes.</p>
    <Button type="submit" className="w-full">Verify with Google</Button>
  </form>

  const input = 'mt-1.5 min-h-11 w-full rounded-xl border border-control bg-canvas px-3 text-base font-normal text-ink'
  return (
    <form method="post" onSubmit={submit} className="space-y-4 text-sm">
      {!enroll && <label className="block font-semibold">Email
        <input className={input} name="email" type="email" autoComplete="username" maxLength={320} required />
      </label>}
      <div>
        <label className="font-semibold" htmlFor="unleak-password">{enroll ? 'New Unleak password' : 'Password'}</label>
        <div className="relative">
          <input className={input + ' pr-12'} name="password" id="unleak-password"
            autoComplete={enroll ? 'new-password' : 'current-password'} type={visible ? 'text' : 'password'}
            minLength={enroll ? 15 : undefined} maxLength={256} required aria-describedby="password-help" />
          <button type="button" aria-label={visible ? 'Hide password' : 'Show password'}
            className="absolute right-0 bottom-0 grid size-11 cursor-pointer place-items-center rounded-xl"
            onClick={() => setVisible(!visible)}>{visible ? <EyeOff size={17} /> : <Eye size={17} />}</button>
        </div>
        <p id="password-help" className="mt-2 text-xs text-muted">{enroll
          ? 'Use at least 15 characters. Choose a unique password for Unleak.'
          : 'Use your Unleak password here. Never enter your Google password.'}</p>
      </div>
      {error && <p role="alert">{error}</p>}
      <Button type="submit" variant="primary" className="w-full" disabled={pending}>
        {pending ? 'Please wait…' : enroll ? 'Save password' : 'Sign in'}
      </Button>
    </form>
  )
}
