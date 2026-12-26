import { useLayoutEffect, useRef, useState, type FormEvent } from 'react'

import { categories, defaults, rules, type Change, type Policy } from '@/api/policies'
import { policyName } from '@/lib/labels'
import { Button } from '@/components/ui/button'

export type Mode = { kind: 'create' } | { kind: 'edit' | 'delete'; policy: Policy }

interface Props {
  mode: Mode
  pending: boolean
  error: string | null
  submit: (change: Change) => void
  close: () => void
}

const field = 'mt-1 block w-full rounded-xl border border-control bg-surface px-3 py-2 font-normal'

export function PolicyDialog({ mode, pending, error, submit, close }: Props) {
  const dialog = useRef<HTMLDialogElement>(null)
  const initial = mode.kind === 'create' ? defaults : mode.policy.config
  const [draft, setDraft] = useState(initial)
  const [threshold, setThreshold] = useState(String(initial.injection.threshold))
  const [invalid, setInvalid] = useState('')
  const deleting = mode.kind === 'delete'

  // Close while the dialog is still attached so focus returns to its trigger.
  useLayoutEffect(() => {
    const element = dialog.current!
    element.showModal()
    return () => element.close()
  }, [])

  function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (pending) return
    if (mode.kind === 'delete') return submit({ method: 'DELETE', id: mode.policy.id })
    const data = new FormData(event.currentTarget)
    const name = String(data.get('name')).trim()
    if (!name) return setInvalid('Enter a policy name.')
    if (draft.is_enabled && !categories.some(key => draft[key].enabled)) {
      return setInvalid('Choose at least one rule for an enabled policy.')
    }
    setInvalid('')
    const body = {
      ...draft, name, description: String(data.get('description')) || null,
      priority: Number(data.get('priority')),
      injection: { ...draft.injection, threshold: Number(threshold) },
    }
    submit(mode.kind === 'create' ? { method: 'POST', body } : { method: 'PUT', id: mode.policy.id, body })
  }

  return (
    <dialog ref={dialog} aria-labelledby="policy-title" onCancel={event => {
      event.preventDefault()
      if (!pending) close()
    }} className="m-auto max-h-[92dvh] w-[min(36rem,94vw)] rounded-3xl border border-line bg-surface text-ink backdrop:bg-black/60">
      <form onSubmit={save} className="text-sm accent-accent">
        <h2 id="policy-title" className="px-5 pt-5 text-2xl font-bold">
          {deleting ? 'Delete policy?' : mode.kind === 'edit' ? 'Edit policy' : 'New policy'}
        </h2>
        {deleting ? <p className="p-5 [overflow-wrap:anywhere]">Remove <strong>{policyName(initial.name)}</strong> from the local workspace? This cannot be undone.</p> :
          <fieldset disabled={pending} className="min-w-0 space-y-4 p-5">
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-[minmax(0,1fr)_9rem]">
              <label>Name<input className={field} name="name" required maxLength={120} defaultValue={initial.name} /></label>
              <label>Priority<input className={field} name="priority" type="number" required min={0} max={2147483647} defaultValue={initial.priority} /></label>
            </div>
            <label className="block">Description (optional)
              <textarea name="description" className={field} rows={2} defaultValue={initial.description ?? ''} />
            </label>
            <div className="flex flex-wrap gap-4">
              <label><input type="checkbox" checked={draft.is_enabled} onChange={e => setDraft({ ...draft, is_enabled: e.target.checked })} /> Enabled</label>
              <label><input type="checkbox" checked={draft.inspect_response} onChange={e => setDraft({ ...draft, inspect_response: e.target.checked })} /> Inspect responses</label>
            </div>
            <div className="space-y-3 rounded-2xl bg-subtle p-4">
              {categories.map(key => (
                <div key={key} className="flex flex-wrap items-center justify-between gap-2">
                  <label className="font-semibold">
                    <input type="checkbox" checked={draft[key].enabled}
                      onChange={e => setDraft({ ...draft, [key]: { ...draft[key], enabled: e.target.checked } })} /> {rules[key].label}
                  </label>
                  <select aria-label={rules[key].label + ' action'} className="rounded-xl border border-control bg-surface p-2 capitalize disabled:opacity-50"
                    disabled={!draft[key].enabled} value={draft[key].action}
                    onChange={e => setDraft({ ...draft, [key]: { ...draft[key], action: e.target.value } })}>
                    {rules[key].actions.map(action => <option key={action} value={action}>{action}</option>)}
                  </select>
                </div>
              ))}
              <label htmlFor="threshold" className="block font-semibold">Injection threshold</label>
              <div className="flex items-center gap-3">
                <input aria-label="Adjust injection threshold" className="min-w-0 flex-1" type="range" min={0} max={1} step={0.01}
                  value={threshold} onChange={e => setThreshold(e.target.value)} />
                <input id="threshold" className="w-24 rounded-xl border border-control bg-surface p-2" type="number" required min={0} max={1} step="any"
                  value={threshold} onChange={e => setThreshold(e.target.value)} />
              </div>
              <p className="text-muted">Scores at or above this threshold match. Lower values can flag more legitimate requests. Default 0.50.</p>
            </div>
          </fieldset>}
        <footer className="sticky bottom-0 space-y-3 border-t border-line bg-surface p-4">
          {(invalid || error) && <p role="alert" className="border-l-4 border-safety-orange pl-3">{invalid || error}</p>}
          <div className="flex flex-wrap justify-end gap-2">
            <Button disabled={pending} onClick={close}>Cancel</Button>
            <Button disabled={pending} variant="primary" type="submit">{pending ? 'Saving…' : deleting ? 'Delete policy' : 'Save policy'}</Button>
          </div>
        </footer>
      </form>
    </dialog>
  )
}
