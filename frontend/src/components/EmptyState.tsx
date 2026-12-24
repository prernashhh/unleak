import type { LucideIcon } from 'lucide-react'
import type { ReactNode } from 'react'

import { Badge } from '@/components/ui/badge'

interface EmptyStateProps {
  icon: LucideIcon
  title: string
  description: string
  phaseLabel: string
  action?: ReactNode
}

export function EmptyState({
  icon: Icon,
  title,
  description,
  phaseLabel,
  action,
}: EmptyStateProps) {
  return (
    <div className="flex flex-col items-start justify-between gap-4 rounded-xl border-2 border-dashed border-dark-ink/35 bg-white p-6 sm:flex-row sm:items-center">
      <div className="flex items-start gap-4">
        <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-lg border-2 border-dark-ink bg-chalk text-dark-ink">
          <Icon className="h-5 w-5" aria-hidden="true" />
        </div>
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-base font-semibold text-dark-ink">{title}</h3>
            <Badge variant="ice">{phaseLabel}</Badge>
          </div>
          <p className="max-w-xl text-sm text-dark-ink/75">{description}</p>
        </div>
      </div>
      {action ? <div className="shrink-0">{action}</div> : null}
    </div>
  )
}
