import { Eye, EyeOff } from 'lucide-react'
import { useState, type FormEvent, type ReactNode } from 'react'

import { authRequest } from '@/api/auth'
import { Button } from '@/components/ui/button'

export const inputClass = 'mt-1.5 min-h-11 w-full rounded-xl border border-control bg-canvas px-3 text-base font-normal text-ink'

export function PasswordInput({ label, name = 'password', autoComplete, minLength, help, error }: {
  label: string
  name?: string
  autoComplete: 'current-password' | 'new-password'
  minLength?: number
  help?: ReactNode
  error?: string
}) {
  const [visible, setVisible] = useState(false)
  return (
    <div>
      <label className="font-semibold" htmlFor={'unleak-' + name}>{label}</label>
      <div className="relative">
        <input className={inputClass + ' pr-12'} name={name} id={'unleak-' + name}
          autoComplete={autoComplete} type={visible ? 'text' : 'password'}
          minLength={minLength} maxLength={256} required aria-invalid={error ? true : undefined}
          aria-describedby={error ? name + '-error' : help ? name + '-help' : undefined} />
        <button type="button" aria-label={(visible ? 'Hide ' : 'Show ') + label.toLowerCase()}
          className="absolute right-0 bottom-0 grid size-11 cursor-pointer place-items-center rounded-xl"
          onClick={() => setVisible(!visible)}>{visible ? <EyeOff size={17} /> : <Eye size={17} />}</button>
      </div>
      {help && <p id={name + '-help'} className="mt-2 text-xs text-muted">{help}</p>}
      {error && <p id={name + '-error'} role="alert">{error}</p>}
    </div>
  )
}

/** Sign in with an email and password. */
export function PasswordForm() {
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (pending) return
    const fields = new FormData(event.currentTarget)
    setPending(true)
    setError('')
    try {
      const { status } = await authRequest('login', {
        email: String(fields.get('email')), password: String(fields.get('password')),
      })
      // A full load starts the console with a fresh session and empty caches.
      if (status === 204) return window.location.replace('/overview')
      setError(status === 429 ? 'Too many attempts. Wait 15 minutes and try again.'
        : status === 401 ? 'Email or password is incorrect. New accounts must verify their email first.'
        : 'Sign-in is unavailable. Please try again.')
    } catch {
      setError('Could not connect. Please try again.')
    }
    setPending(false)
  }

  return (
    <form method="post" onSubmit={submit} aria-busy={pending} className="space-y-4 text-sm">
      <label className="block font-semibold">Email
        <input className={inputClass} name="email" type="email" autoComplete="username" maxLength={320} required />
      </label>
      <PasswordInput label="Password" autoComplete="current-password"
        help="Use your Unleak password here. Never enter your Google password." />
      {error && <p role="alert">{error}</p>}
      <Button type="submit" variant="primary" className="w-full" disabled={pending}>
        {pending ? 'Please wait…' : 'Sign in'}
      </Button>
    </form>
  )
}
