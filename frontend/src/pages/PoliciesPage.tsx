import { Plus, SlidersHorizontal } from 'lucide-react'
import { useState } from 'react'

import { categories, changeError, rules, usePolicies, usePolicyChange, type Change } from '@/api/policies'
import { ConsoleDenied } from '@/api/requests'
import { useMember } from '@/api/session'
import { EmptyState, ErrorState, LoadingState } from '@/components/EmptyState'
import { PolicyDialog, type Mode } from '@/components/PolicyDialog'
import { Status } from '@/components/Status'
import { policyName } from '@/lib/labels'
import { Button } from '@/components/ui/button'

export function PoliciesPage() {
  const readOnly = useMember()?.role === 'viewer'
  const query = usePolicies()
  const change = usePolicyChange()
  const [mode, setMode] = useState<Mode | null>(null)
  const error = change.error && changeError(change.error)

  function open(next: Mode | null) {
    change.reset()
    setMode(next)
  }

  function submit(request: Change) {
    change.mutate(request, { onSuccess: () => setMode(null) })
  }

  return (
    <div className="space-y-5">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-4xl font-bold">Policies</h1>
          <p className="mt-2 text-sm text-muted">Lower numbers run first. Block takes precedence over redact, then allow.</p>
        </div>
        {readOnly ? <p className="text-sm text-muted">View only</p> : <Button variant="primary" disabled={!query.isSuccess || change.isPending} onClick={() => open({ kind: 'create' })}>
          <Plus size={18} aria-hidden />New policy
        </Button>}
      </header>
      {!mode && error && <p role="alert" className="surface border-l-4 border-l-safety-orange p-4">{error}</p>}
      {query.isPending ? <LoadingState label="Loading policies" />
        : query.isError ? <ErrorState denied={query.error instanceof ConsoleDenied} onRetry={() => query.refetch()} />
        : !query.data.length ? <EmptyState icon={SlidersHorizontal} title="No policies" description="Add a rule for credentials, personal data or prompt injection." />
        : query.data.map(policy => {
          const { id, config } = policy
          return (
            <article key={id} className="item-enter surface transition-shadow hover:shadow-lg grid gap-4 p-5 sm:p-6 xl:grid-cols-[minmax(0,2fr)_minmax(0,3fr)_auto] xl:items-center xl:gap-8">
              <div className="min-w-0 space-y-2">
              <div className="flex flex-wrap items-center gap-3">
                <h2 className="text-xl font-bold [overflow-wrap:anywhere]">{policyName(config.name)}</h2>
                <span className="text-sm font-semibold">{config.is_enabled ? 'Enabled' : 'Disabled'}</span>
                <span className="text-sm text-muted">Priority {config.priority}</span>
              </div>
              {config.description && <details className="text-sm text-muted">
                <summary className="cursor-pointer font-medium">Description</summary>
                <p className="mt-1 [overflow-wrap:anywhere]">{config.description}</p>
              </details>}
              </div>
              <dl className="grid gap-4 sm:grid-cols-3 sm:divide-x sm:divide-line">
                {categories.map(key => (
                  <div key={key} className="flex flex-wrap items-center justify-between gap-2 sm:flex-col sm:items-start sm:not-first:pl-5">
                    <dt className="text-sm font-semibold">{rules[key].label}
                      {key === 'injection' && config.injection.enabled && <span className="font-normal"> ≥ {config.injection.threshold}</span>}
                    </dt>
                    <dd>{config[key].enabled ? <Status state={config[key].action} /> : 'Off'}</dd>
                  </div>
                ))}
              </dl>
              <div className="flex flex-wrap items-center justify-between gap-3 xl:flex-col xl:items-end">
                <span className="text-sm text-muted">{config.inspect_response ? 'Requests and responses' : 'Requests only'}</span>
                {!readOnly && <fieldset disabled={change.isPending} className="flex flex-wrap gap-1">
                  <Button size="sm" onClick={() => open({ kind: 'edit', policy })}>Edit</Button>
                  <Button size="sm" variant="ghost" onClick={() => submit({ method: 'PATCH', id, body: { is_enabled: !config.is_enabled } })}>
                    {config.is_enabled ? 'Disable' : 'Enable'}
                  </Button>
                  <Button size="sm" variant="ghost" onClick={() => open({ kind: 'delete', policy })}>Delete</Button>
                </fieldset>}
              </div>
            </article>
          )
        })}
      {mode && <PolicyDialog mode={mode} pending={change.isPending} error={error} submit={submit} close={() => open(null)} />}
    </div>
  )
}
