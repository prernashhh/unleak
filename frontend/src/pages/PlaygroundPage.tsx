import { FlaskConical } from 'lucide-react'

import { EmptyState } from '@/components/EmptyState'
import { Badge } from '@/components/ui/badge'

export function PlaygroundPage() {
  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="font-display text-2xl font-bold text-dark-ink">Playground</h1>
          <p className="text-sm text-dark-ink/75">
            Test synthetic prompts against Sieve&apos;s five-stage security checkpoint.
          </p>
        </div>
        <Badge variant="lime">Local sandbox</Badge>
      </header>

      <EmptyState
        icon={FlaskConical}
        title="Interactive checkpoint sandbox coming in Phase 6"
        description="Once detection and policy engines are active, you can run synthetic prompts here and inspect live stage-by-stage decisions without persisting sensitive text."
        phaseLabel="Phases 5 & 6"
      />
    </div>
  )
}
