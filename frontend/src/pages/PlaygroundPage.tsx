import { FlaskConical } from 'lucide-react'

import { EmptyState } from '@/components/EmptyState'
import { ButtonLink } from '@/components/ui/button'

export function PlaygroundPage() {
  return (
    <div className="space-y-6">
      <h1 className="text-4xl font-bold">Playground</h1>
      <EmptyState icon={FlaskConical} title="The sandbox is not connected"
        description="Use synthetic prompts when testing inspection rules. Playground runs stay local and never call a provider."
        action={<ButtonLink to="/">Back to overview</ButtonLink>} />
    </div>
  )
}
