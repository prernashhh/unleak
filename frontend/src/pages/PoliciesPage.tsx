import { SlidersHorizontal } from 'lucide-react'

import { EmptyState } from '@/components/EmptyState'
import { ButtonLink } from '@/components/ui/button'

export function PoliciesPage() {
  return (
    <div className="space-y-6">
      <h1 className="text-4xl font-bold">Policies</h1>
      <EmptyState icon={SlidersHorizontal} title="Policy controls are not connected"
        description="Workspace rules determine what gets blocked, redacted or allowed. You can’t edit them here yet."
        action={<ButtonLink to="/">Back to overview</ButtonLink>} />
    </div>
  )
}
