import { useQuery } from '@tanstack/react-query'
import { X } from 'lucide-react'
import { useLayoutEffect, useRef } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'

import { ConsoleDenied, requestOptions, stages, type Inspection } from '@/api/requests'
import { ErrorState, LoadingState } from '@/components/EmptyState'
import { Findings, MatchedPolicies, Outcome } from '@/components/Inspection'
import { providerActivity, reasons, requestName } from '@/lib/labels'
import { Button } from '@/components/ui/button'

function InspectionDetails({ row }: { row: Inspection }) {
  const timings = Object.entries(row.stage_timings)
  return (
    <div className="space-y-5 px-5 py-6 text-sm sm:px-8">
      <div className="space-y-3">
        <div className="flex flex-wrap items-center gap-2">
          <Outcome inspection={row} />
          <span>{row.source === 'playground' ? 'Playground' : 'Gateway · ' + providerActivity(row)}</span>
          {!row.incomplete && <span>· HTTP {row.status_code} · {row.latency_ms.toLocaleString()} ms</span>}
        </div>
        <p className="text-muted">{new Date(row.created_at).toLocaleString()}</p>
        {row.incomplete && <p role="status">No final result recorded. Provider delivery is unknown.</p>}
      </div>
      <Findings items={row.findings} showStage />
      {!!row.matched_policy_ids.length && <MatchedPolicies ids={row.matched_policy_ids} />}
      {!!row.reason_codes.length && <details>
        <summary className="cursor-pointer font-semibold">Decision reasons</summary>
        {row.reason_codes.map(code => (
          <p key={code} className="mt-2">{reasons.get(code) ?? 'Policy decision'} <code className="text-xs text-muted break-all">{code}</code></p>
        ))}
      </details>}
      <section>
        <h3 className="mb-2 text-lg font-bold">Stage timings</h3>
        {!timings.length && <p className="text-muted">No timings recorded.</p>}
        <ol className="divide-y divide-line">
          {timings.map(([name, timing]) => (
            <li key={name} className="grid grid-cols-[1fr_auto_auto] items-center gap-3 py-3">
              <span>{stages.get(name)}</span>
              <span className="text-xs font-semibold uppercase text-muted">{timing.status}</span>
              <span className="min-w-14 text-right tabular-nums">{timing.duration_ms} ms</span>
            </li>
          ))}
        </ol>
      </section>
    </div>
  )
}

export function RequestPanel({ id, search }: { id: string; search: string }) {
  const dialog = useRef<HTMLDialogElement>(null)
  const navigate = useNavigate()
  const { state } = useLocation()
  const query = useQuery(requestOptions(id))

  // Close before React detaches the dialog so the browser restores focus.
  useLayoutEffect(() => {
    const panel = dialog.current!
    panel.showModal()
    return () => panel.close()
  }, [])

  function close() {
    if (state?.fromList || state?.fromOverview) void navigate(-1)
    else void navigate('/requests' + search, { replace: true })
  }

  return (
    <dialog ref={dialog} aria-labelledby="panel-title" onCancel={event => { event.preventDefault(); close() }}
      className="drawer fixed inset-y-0 right-0 left-auto m-0 h-dvh max-h-none w-full max-w-lg overflow-y-auto overscroll-contain bg-surface text-ink shadow-xl backdrop:bg-black/50 sm:max-w-xl">
      <header className="sticky top-0 z-10 flex items-center justify-between gap-2 border-b border-line bg-subtle px-5 py-4 sm:px-8">
        <h2 id="panel-title" className="text-2xl font-bold">{query.data ? requestName(query.data.request_number) : 'Inspection details'}</h2>
        <Button variant="ghost" aria-label="Close inspection" onClick={close} className="size-11 p-0">
          <X className="size-5" aria-hidden />
        </Button>
      </header>
      {query.isError ? <ErrorState denied={query.error instanceof ConsoleDenied} onRetry={() => void query.refetch()} />
        : query.isPending ? <LoadingState label="Loading inspection…" />
        : <InspectionDetails row={query.data} />}
    </dialog>
  )
}
