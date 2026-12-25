import { useQuery } from '@tanstack/react-query'
import { ListFilter } from 'lucide-react'
import { useParams } from 'react-router-dom'

import { ConsoleDenied, requestOptions } from '@/api/overview'
import { EmptyState, ErrorState, LoadingState } from '@/components/EmptyState'
import { DetectionCategories, InspectionTime, Outcome } from '@/components/Inspection'
import { ButtonLink } from '@/components/ui/button'

function RequestDetail({ id }: { id: string }) {
  const query = useQuery(requestOptions(id))
  if (query.isError) return <ErrorState denied={query.error instanceof ConsoleDenied} onRetry={() => void query.refetch()} />
  if (query.isPending) return <LoadingState label="Loading inspection…" />
  const row = query.data
  return (
    <dl className="surface grid gap-5 p-6 sm:grid-cols-[10rem_1fr]">
      <dt>Request ID</dt><dd className="font-mono text-sm break-all">{row.request_id}</dd>
      <dt>Received</dt><dd><InspectionTime date={row.created_at} /></dd>
      <dt>Outcome</dt><dd><Outcome inspection={row} /> · HTTP {row.status_code}</dd>
      <dt>Provider</dt><dd className="capitalize">{row.provider_type}</dd>
      <dt>Latency</dt><dd>{row.uncertain ? 'Unavailable' : row.latency_ms.toLocaleString() + ' ms'}</dd>
      <dt>Detections</dt><dd><DetectionCategories inspection={row} /></dd>
    </dl>
  )
}

export function RequestsPage() {
  const { requestId } = useParams()
  if (requestId) return (
    <div className="space-y-6">
      <ButtonLink to="/">Back to overview</ButtonLink>
      <h1 className="text-3xl font-bold">Inspection details</h1>
      <RequestDetail id={requestId} />
    </div>
  )
  return (
    <div className="space-y-6">
      <h1 className="text-4xl font-bold">Requests</h1>
      <EmptyState icon={ListFilter} title="Request history is not connected"
        description="This view will show decisions, findings and timings. Audit records exclude prompt and response text."
        action={<ButtonLink to="/">Back to overview</ButtonLink>} />
    </div>
  )
}
