import { usePolicies } from '@/api/policies'
import { policyName } from '@/lib/labels'
import { categoryLabels, type Inspection, type Summary, type Trace } from '@/api/requests'
import { Status } from '@/components/Status'
import { Badge } from '@/components/ui/badge'

export function DetectionCategories({ inspection }: { inspection: Inspection }) {
  if (!inspection.categories.length) {
    return <span className="text-muted">{inspection.decision === 'error' ? 'No findings recorded' : 'No findings'}</span>
  }
  return (
    <span className="min-w-0 text-muted">
      {inspection.categories.map(([category, matches]) =>
        (categoryLabels.get(category) ?? 'Other finding') + (matches > 1 ? ' × ' + matches : '')
      ).join(', ')}
    </span>
  )
}

export function Outcome({ inspection }: { inspection: Summary }) {
  if (inspection.incomplete) return <Badge variant="neutral">Incomplete</Badge>
  if (inspection.decision === 'error') return <Badge variant="orange">Failed</Badge>
  return <Status state={inspection.decision} />
}

export function InspectionTime({ date }: { date: string }) {
  return (
    <time dateTime={date} title={new Date(date).toLocaleString()}>
      {new Date(date).toLocaleString(undefined, { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })}
    </time>
  )
}


const findingStages = new Map(Object.entries({
  request_pii: 'Request privacy', request_credential: 'Request credentials',
  request_injection: 'Request injection', response_inspection: 'Response inspection',
}))

export function Findings({ items, showStage = false }: { items: Trace['findings']; showStage?: boolean }) {
  return (
    <section>
      <h3 className="text-lg font-bold">Findings</h3>
      {!items.length && <p className="mt-1 text-muted">No findings recorded.</p>}
      <ul className="divide-y divide-line">
        {items.map((item, index) => (
          <li key={index} className="space-y-1 py-2">
            <div className="flex flex-wrap items-baseline justify-between gap-1">
              <strong>{categoryLabels.get(item.category) ?? 'Other finding'}{item.match_count > 1 && ' × ' + item.match_count}</strong>
              <span className="font-medium capitalize">{item.action_taken}</span>
            </div>
            <p className="text-muted">
              {showStage && findingStages.has(item.stage) && findingStages.get(item.stage) + ' · '}
              {item.severity} severity
              {item.confidence !== null && ' · ' + (item.confidence * 100).toFixed(1) + '% confidence'}
            </p>
          </li>
        ))}
      </ul>
    </section>
  )
}

export function MatchedPolicies({ ids }: { ids: string[] }) {
  const policies = usePolicies()
  return (
    <section>
      <h3 className="mb-1 text-lg font-bold">Matched policies</h3>
      <ul className="space-y-1">
        {ids.map(id => {
          const policy = policies.data?.find(item => item.id === id)
          return (
            <li key={id} className="[overflow-wrap:anywhere]">
              {policy ? policyName(policy.config.name) : policies.isPending ? 'Loading policy…' : 'Policy unavailable'}
            </li>
          )
        })}
      </ul>
    </section>
  )
}
