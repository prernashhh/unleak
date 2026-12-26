import { useQuery } from '@tanstack/react-query'
import { X } from 'lucide-react'
import { useEffect, useRef } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'

import { categoryLabels, ConsoleDenied, requestOptions, stages, type Inspection } from '@/api/requests'
import { ErrorState, LoadingState } from '@/components/EmptyState'
import { Outcome } from '@/components/Inspection'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'

const findingStages = new Map(Object.entries({
  request_pii: 'Request privacy', request_credential: 'Request credentials',
  request_injection: 'Request injection', response_inspection: 'Response inspection',
}))

function InspectionDetails({ row }: { row: Inspection }) {
  const timings = Object.entries(row.stage_timings)
  return (
    <div className="space-y-7 px-5 py-6 text-sm sm:px-8">
      <div className="space-y-3">
        <div className="flex flex-wrap items-center gap-2">
          <Outcome inspection={row} />
          <span className="capitalize">{row.source}</span>
          {!row.incomplete && <span>· HTTP {row.status_code} · {row.latency_ms.toLocaleString()} ms</span>}
        </div>
        <p className="text-muted">{new Date(row.created_at).toLocaleString()}</p>
        <p className="font-mono text-xs break-all">{row.request_id}</p>
        {row.incomplete && <p role="status">No final result recorded. Provider delivery is unknown.</p>}
      </div>
      <section>
        <h3 className="mb-2 text-lg font-bold">Findings</h3>
        {!row.findings.length && <p className="text-muted">No findings recorded.</p>}
        <ul className="divide-y divide-line">
          {row.findings.map((finding, i) => (
            <li key={i} className="space-y-1 py-3">
              <div className="flex flex-wrap items-center gap-2">
                <strong>{categoryLabels.get(finding.category) ?? 'Other detection'} × {finding.match_count}</strong>
                <Badge variant={finding.severity === 'high' || finding.severity === 'critical' ? 'orange' : 'ice'}>
                  {finding.severity}
                </Badge>
              </div>
              <p className="text-muted">
                {findingStages.get(finding.stage)} · {finding.action_taken}
                {finding.confidence !== null && ` · ${(finding.confidence * 100).toFixed(1)}% confidence`}
              </p>
            </li>
          ))}
        </ul>
      </section>
      <section>
        <h3 className="mb-2 text-lg font-bold">Matched policies</h3>
        {!row.matched_policy_ids.length && <p className="text-muted">No matches recorded.</p>}
        {row.matched_policy_ids.map(id => <p key={id} className="font-mono text-xs leading-6 break-all">{id}</p>)}
      </section>
      <section>
        <h3 className="mb-2 text-lg font-bold">Reason codes</h3>
        <div className="flex flex-wrap gap-2">
          {!row.reason_codes.length && <p className="text-muted">No reasons recorded.</p>}
          {row.reason_codes.map(code => <Badge key={code} className="font-mono break-all">{code}</Badge>)}
        </div>
      </section>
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

  useEffect(() => {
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
      className="fixed inset-y-0 right-0 left-auto m-0 h-dvh max-h-none w-full max-w-lg overflow-y-auto overscroll-contain bg-white text-dark-ink shadow-xl backdrop:bg-forest/40">
      <header className="sticky top-0 flex items-center justify-between gap-2 border-b border-line bg-chalk px-5 py-4 sm:px-8">
        <h2 id="panel-title" className="text-2xl font-bold">Inspection details</h2>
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
