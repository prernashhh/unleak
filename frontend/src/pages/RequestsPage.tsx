import { ListFilter } from 'lucide-react'

import { EmptyState } from '@/components/EmptyState'
import { Badge } from '@/components/ui/badge'

export function RequestsPage() {
  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="font-display text-2xl font-bold text-dark-ink">Requests</h1>
          <p className="text-sm text-dark-ink/75">
            Sanitized audit log of gateway and playground checkpoint evaluations.
          </p>
        </div>
        <Badge variant="chalk">Metadata-only audit</Badge>
      </header>

      <EmptyState
        icon={ListFilter}
        title="Request inspector is ready for traffic"
        description="Filterable decisions (ALLOW, REDACT, BLOCK), stage timings, and finding categories will populate here once the gateway audit API is wired."
        phaseLabel="Phase 5"
      />
    </div>
  )
}
