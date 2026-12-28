import { useQuery } from '@tanstack/react-query'
import { Copy, KeyRound, Plus } from 'lucide-react'
import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Navigate } from 'react-router-dom'

import { consoleFetch, useMember } from '@/api/session'
import { Button } from '@/components/ui/button'
import { Example, mockRequest } from './QuickstartPage'

interface KeyInfo {
  id: string
  name: string
  key_prefix: string
  is_active: boolean
  created_at: string
  expires_at: string | null
  revoked_at: string | null
  last_used_at: string | null
}

const example = mockRequest.replace('$gatewayKey', '$env:UNLEAK_GATEWAY_KEY')
const field = 'mt-2 w-full min-w-0 rounded-xl border border-control bg-surface p-3 text-ink'

function KeyDialog({ target, close, refresh }: {
  target: KeyInfo | null
  close: () => void
  refresh: () => void
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const copyButton = useRef<HTMLButtonElement>(null)
  const [secret, setSecret] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [feedback, setFeedback] = useState('')
  useEffect(() => {
    dialog.current?.showModal()
  }, [])
  useEffect(() => {
    if (secret) copyButton.current?.focus()
  }, [secret])

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy || secret) return
    const fields = new FormData(event.currentTarget)
    const expires = String(fields.get('expires') || '')
    const name = String(fields.get('name') || '').trim()
    if (!target && !name) return setError('Enter a key name.')
    if (expires && !(Date.parse(expires) > Date.now())) return setError('Choose a future time.')
    setBusy(true)
    setError('')
    try {
      const response = target
        ? await consoleFetch('api-keys/' + target.id, { method: 'DELETE' })
        : await consoleFetch('api-keys', {
          method: 'POST', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ name, expires_at: expires ? new Date(expires).toISOString() : null }),
        })
      if (response.status === 422) return setError('Check the name and expiration. Keep secrets out of the name.')
      if (!response.ok) throw new Error()
      if (target) dialog.current?.close()
      else setSecret((await response.json()).key)
    } catch {
      setError('Could not confirm the change. Check the key list before trying again.')
    } finally {
      setBusy(false)
      refresh()
    }
  }

  async function copy() {
    try {
      await navigator.clipboard.writeText(secret)
      setFeedback('Copied')
    } catch {
      setFeedback('Select the key and copy it manually.')
    }
  }

  return (
    <dialog ref={dialog} aria-labelledby="key-title" onClose={close}
      onCancel={event => { if (busy) event.preventDefault() }}
      className="m-auto w-[min(30rem,92vw)] rounded-3xl bg-surface p-5 text-ink shadow-xl backdrop:bg-black/50 sm:p-7">
      <h2 id="key-title" className="mb-4 text-2xl font-bold">
        {secret ? 'Save your API key' : target ? 'Revoke API key?' : 'Create API key'}
      </h2>
      {secret ? <div className="space-y-4">
        <p>This is the only time you can see the full key. Save it in a server-side secret store.</p>
        <code className="block select-all rounded-xl bg-subtle p-4 break-all">{secret}</code>
        <p role="status" className="text-sm">{feedback}</p>
        <div className="flex flex-wrap justify-end gap-2">
          <button ref={copyButton} onClick={copy} className="flex min-h-11 cursor-pointer items-center gap-2 rounded-full border border-control px-4 text-sm font-semibold hover:bg-subtle">
            <Copy size={16} aria-hidden />Copy key
          </button>
          <Button variant="primary" onClick={() => dialog.current?.close()}>Done</Button>
        </div>
      </div> : <form onSubmit={submit} className="space-y-5">
        {target ? <p className="break-words">Applications using <strong>{target.name}</strong> ({target.key_prefix}) will lose access immediately. This cannot be undone.</p>
          : <>
            <label className="block">Key name
              <input className={field} name="name" required maxLength={120} autoComplete="off" placeholder="Staging API" />
            </label>
            <label className="block">Expiration (optional, local time)
              <input className={field} type="datetime-local" name="expires" />
            </label>
          </>}
        {error && <p role="alert">{error}</p>}
        <div className="flex flex-wrap justify-end gap-2">
          <Button disabled={busy} onClick={() => dialog.current?.close()}>Cancel</Button>
          <Button type="submit" variant="primary" disabled={busy} className={target ? 'bg-safety-orange text-dark-ink' : ''}>
            {busy ? 'Saving…' : target ? 'Revoke key' : 'Create key'}
          </Button>
        </div>
      </form>}
    </dialog>
  )
}

function OwnerKeys({ workspace }: { workspace: string }) {
  const [target, setTarget] = useState<KeyInfo | null | undefined>()
  const keys = useQuery({
    queryKey: ['api-keys'], retry: false, staleTime: 0, refetchOnWindowFocus: true,
    queryFn: async ({ signal }): Promise<KeyInfo[]> => {
      const response = await consoleFetch('api-keys', { signal })
      if (!response.ok) throw new Error()
      return response.json()
    },
  })
  const [now, setNow] = useState(Date.now)
  useEffect(() => {
    const next = Math.min(...(keys.data ?? []).map(key => Date.parse(key.expires_at ?? '')).filter(t => t > now))
    if (!Number.isFinite(next)) return
    const timer = window.setTimeout(() => setNow(Date.now()), Math.min(2147483647, Math.max(1, next - Date.now())))
    return () => window.clearTimeout(timer)
  }, [keys.data, now])

  return <article className="space-y-7">
    <header className="flex flex-wrap items-center justify-between gap-4">
      <div className="min-w-0">
        <h1 className="text-4xl font-bold">API Keys</h1>
        <p className="mt-2 text-muted [overflow-wrap:anywhere]">Manage gateway access for {workspace}.</p>
      </div>
      <Button variant="primary" onClick={() => setTarget(null)}><Plus size={18} aria-hidden />Create API key</Button>
    </header>
    <section aria-label="Workspace keys" className="surface divide-y divide-line">
      {keys.isPending ? <p className="p-5" role="status">Loading keys…</p>
        : keys.isError ? <div className="p-5" role="alert">Could not load keys. <Button onClick={() => void keys.refetch()}>Retry</Button></div>
        : !keys.data.length ? <div className="space-y-2 p-8 text-center">
          <KeyRound className="mx-auto text-accent" aria-hidden />
          <h2 className="text-xl font-bold">No API keys yet</h2>
          <p className="text-muted">Create a separate key for each application so you can revoke access individually.</p>
        </div> : keys.data.map(key => {
          const status = key.revoked_at || !key.is_active ? 'Revoked'
            : key.expires_at && Date.parse(key.expires_at) <= now ? 'Expired' : 'Active'
          return <div key={key.id} className="item-enter flex flex-wrap items-center gap-4 p-5">
            <div className="min-w-0 flex-1 basis-64">
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="font-bold [overflow-wrap:anywhere]">{key.name}</h2>
                <span className={'rounded-full px-3 py-1 text-xs font-semibold ' + (status === 'Active'
                  ? 'bg-electric-lime text-dark-ink' : status === 'Expired' ? 'bg-ice-blue text-dark-ink' : 'bg-subtle')}>{status}</span>
              </div>
              <code className="text-sm text-muted">{key.key_prefix}…</code>
            </div>
            <div className="flex-1 basis-56 text-sm leading-relaxed text-muted">
              <p>Created {new Date(key.created_at).toLocaleString()}</p>
              <p>{key.last_used_at ? 'Last used ' + new Date(key.last_used_at).toLocaleString() : 'Never used'}</p>
              <p>{key.revoked_at ? 'Revoked ' + new Date(key.revoked_at).toLocaleString()
                : key.expires_at ? (status === 'Expired' ? 'Expired ' : 'Expires ') + new Date(key.expires_at).toLocaleString() : 'No expiration'}</p>
            </div>
            {status === 'Active' && <Button onClick={() => setTarget(key)}>Revoke</Button>}
          </div>
        })}
    </section>
    <section className="grid items-start gap-5 lg:grid-cols-[1fr_2fr]">
      <div className="space-y-3">
        <h2 className="text-2xl font-bold">Try the mock gateway</h2>
        <p className="text-muted">Set <code>UNLEAK_GATEWAY_KEY</code> privately in your shell. Keep the key out of browser code and source control.</p>
        <p className="text-muted">Run this example with the local mock provider. A successful request returns <code>chat.completion</code>.</p>
      </div>
      <Example code={example} label="gateway request" />
    </section>
    {target !== undefined && <KeyDialog target={target} close={() => setTarget(undefined)} refresh={() => void keys.refetch()} />}
  </article>
}

export function ApiKeysPage() {
  const member = useMember()
  return member?.role === 'owner' ? <OwnerKeys workspace={member.workspace_name} /> : <Navigate to={member ? '/overview' : '/'} replace />
}
