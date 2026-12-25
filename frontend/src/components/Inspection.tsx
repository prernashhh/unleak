import type { Inspection } from '@/api/overview'
import { Status } from '@/components/Status'
import { Badge } from '@/components/ui/badge'

const categoryLabels = new Map(Object.entries({
  API_KEY: 'API key', AWS_ACCESS_KEY: 'AWS access key', GITHUB_TOKEN: 'GitHub token',
  PRIVATE_KEY: 'Private key', BEARER_TOKEN: 'Bearer token', PASSWORD: 'Password',
  PROMPT_INJECTION: 'Prompt injection', EMAIL_ADDRESS: 'Email', CREDIT_CARD: 'Credit card',
  PERSON: 'Name', LOCATION: 'Location', PHONE_NUMBER: 'Phone number',
}))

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

export function Outcome({ inspection }: { inspection: Inspection }) {
  if (inspection.uncertain) return <Badge variant="chalk">Failed or incomplete</Badge>
  return <Status state={inspection.decision} />
}

export function InspectionTime({ date }: { date: string }) {
  return (
    <time dateTime={date} title={new Date(date).toLocaleString()}>
      {new Date(date).toLocaleString(undefined, { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })}
    </time>
  )
}
