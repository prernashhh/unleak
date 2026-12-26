import { categoryLabels, type Inspection, type Summary } from '@/api/requests'
import { Status } from '@/components/Status'
import { Badge } from '@/components/ui/badge'

export function DetectionCategories({ inspection }: { inspection: Inspection }) {
  if (!inspection.categories.length) {
    return <span className="text-muted">{inspection.decision === 'error' ? 'No findings recorded' : 'No detections'}</span>
  }
  return (
    <span className="flex flex-wrap gap-1.5">
      {inspection.categories.map(([category, matches]) => (
        <Badge key={category}>
          {categoryLabels.get(category) ?? 'Other detection'}{matches > 1 && ` × ${matches}`}
        </Badge>
      ))}
    </span>
  )
}

export function Outcome({ inspection }: { inspection: Summary }) {
  if (inspection.incomplete) return <Badge variant="chalk">Incomplete</Badge>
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
