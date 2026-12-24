import { SlidersHorizontal } from 'lucide-react'

import { EmptyState } from '@/components/EmptyState'
import { Badge } from '@/components/ui/badge'

export function PoliciesPage() {
  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="font-display text-2xl font-bold text-dark-ink">Policies</h1>
          <p className="text-sm text-dark-ink/75">
            Deterministic workspace rules evaluated in priority order (BLOCK &gt; REDACT &gt; ALLOW).
          </p>
        </div>
        <Badge variant="ice">Seeded: default-baseline</Badge>
      </header>

      <EmptyState
        icon={SlidersHorizontal}
        title="Policy editor unlocks in Phase 5"
        description="The baseline policy schema is seeded in PostgreSQL. Interactive rule toggling, priority ordering, and injection thresholds will connect here next."
        phaseLabel="Phases 5 & 6"
      />
    </div>
  )
}
