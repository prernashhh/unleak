import { Plus, SlidersHorizontal } from 'lucide-react'
import { useState } from 'react'

import { categories, changeError, rules, usePolicies, usePolicyChange, type Change } from '@/api/policies'
import { ConsoleDenied } from '@/api/requests'
import { EmptyState, ErrorState, LoadingState } from '@/components/EmptyState'
import { PolicyDialog, type Mode } from '@/components/PolicyDialog'
import { Status } from '@/components/Status'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'

export function PoliciesPage() {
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
          <p className="mt-2 text-sm text-muted">Lower priorities run first. Block overrides redact, and redact overrides allow.</p>
        </div>
        <Button variant="primary" disabled={!query.isSuccess || change.isPending} onClick={() => open({ kind: 'create' })}>
          <Plus size={18} aria-hidden />New policy
        </Button>
      </header>
      {!mode && error && <p role="alert" className="surface border-l-4 border-l-safety-orange p-4">{error}</p>}
      {query.isPending ? <LoadingState label="Loading policies" />
        : query.isError ? <ErrorState denied={query.error instanceof ConsoleDenied} onRetry={() => query.refetch()} />
        : !query.data.length ? <EmptyState icon={SlidersHorizontal} title="No policies" description="Create a policy to define workspace protections." />
        : query.data.map(policy => {
          const { id, config } = policy
          return (
            <article key={id} className="surface space-y-4 p-5 sm:p-6">
              <div className="flex flex-wrap items-center gap-3">
                <h2 className="text-xl font-bold [overflow-wrap:anywhere]">{config.name}</h2>
                <Badge variant={config.is_enabled ? 'lime' : 'chalk'}>{config.is_enabled ? 'Enabled' : 'Disabled'}</Badge>
                <span className="text-sm text-muted">Priority {config.priority}</span>
              </div>
              {config.description && <p className="text-sm text-muted [overflow-wrap:anywhere]">{config.description}</p>}
              <dl className="grid gap-4 rounded-2xl bg-chalk p-4 sm:grid-cols-3">
                {categories.map(key => (
                  <div key={key} className="flex flex-wrap items-center justify-between gap-2 sm:flex-col sm:items-start">
                    <dt className="text-sm font-semibold">{rules[key].label}
                      {key === 'injection' && config.injection.enabled && <span className="font-normal"> ≥ {config.injection.threshold}</span>}
                    </dt>
                    <dd>{config[key].enabled ? <Status state={config[key].action} /> : 'Off'}</dd>
                  </div>
                ))}
              </dl>
              <div className="flex flex-wrap items-center justify-between gap-3">
                <span className="text-sm text-muted">{config.inspect_response ? 'Requests and responses' : 'Requests only'}</span>
                <fieldset disabled={change.isPending} className="flex flex-wrap gap-1">
                  <Button size="sm" onClick={() => open({ kind: 'edit', policy })}>Edit</Button>
                  <Button size="sm" variant="ghost" onClick={() => submit({ method: 'PATCH', id, body: { is_enabled: !config.is_enabled } })}>
                    {config.is_enabled ? 'Disable' : 'Enable'}
                  </Button>
                  <Button size="sm" variant="ghost" onClick={() => open({ kind: 'delete', policy })}>Delete</Button>
                </fieldset>
              </div>
            </article>
          )
        })}
      {mode && <PolicyDialog mode={mode} pending={change.isPending} error={error} submit={submit} close={() => open(null)} />}
    </div>
  )
}
