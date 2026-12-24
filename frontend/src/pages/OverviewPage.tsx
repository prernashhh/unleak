import { Activity, ArrowRight, ListFilter } from 'lucide-react'
import { Link } from 'react-router-dom'

import { API_BASE_URL, useHealthQuery } from '@/api/health'
import { EmptyState } from '@/components/EmptyState'
import { GuardianMascot } from '@/components/GuardianMascot'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'

const CHECKPOINT_STAGES = [
  '1. Request Inspection',
  '2. Privacy Detection',
  '3. Threat Screening',
  '4. Policy Evaluation',
  '5. Forwarding Decision',
] as const

export function OverviewPage() {
  const healthQuery = useHealthQuery()
  const isOnline = healthQuery.isSuccess && healthQuery.data?.status === 'ok'

  return (
    <div className="space-y-8">
      {/* Illustrated Electric-Lime Welcome Banner */}
      <section
        aria-label="Sieve welcome banner"
        className="flex flex-col justify-between gap-6 rounded-2xl border-2 border-dark-ink bg-electric-lime p-6 sm:flex-row sm:items-center sm:p-8"
      >
        <div className="max-w-2xl space-y-4">
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant="white">Workspace: local-default</Badge>
            <Badge variant={isOnline ? 'white' : 'orange'}>
              {healthQuery.isPending
                ? 'Checking /health...'
                : isOnline
                  ? `Connected · ${healthQuery.data.service} (${healthQuery.data.environment})`
                  : `Offline · ${API_BASE_URL}/health unreachable`}
            </Badge>
          </div>

          <div className="space-y-2">
            <h1 className="font-display text-3xl font-bold text-dark-ink sm:text-4xl">
              Think freely. Share safely.
            </h1>
            <p className="text-sm leading-relaxed text-dark-ink/85 sm:text-base">
              Sieve inspects LLM prompts and responses through deterministic privacy, credential,
              and threat checkpoints before anything leaves your workspace.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-3 pt-1">
            <Link to="/playground">
              <Button variant="primary">
                Open Playground
                <ArrowRight className="h-4 w-4" aria-hidden="true" />
              </Button>
            </Link>
            <Link to="/policies">
              <Button variant="outline">View Policies</Button>
            </Link>
          </div>
        </div>

        <div className="flex items-center justify-center rounded-xl border-2 border-dark-ink bg-chalk/90 p-4">
          <GuardianMascot online={isOnline} />
        </div>
      </section>

      {/* Essential Metrics (honest Phase 1 state — no fabricated counts) */}
      <section aria-label="Essential metrics" className="grid gap-4 sm:grid-cols-3">
        <div className="rounded-xl border-2 border-dark-ink bg-white p-5">
          <p className="text-xs font-medium uppercase tracking-wider text-dark-ink/65">
            Inspected Requests
          </p>
          <p className="mt-2 font-display text-3xl font-bold text-dark-ink">0</p>
          <p className="mt-1 text-xs text-dark-ink/70">Gateway proxy active in Phase 2</p>
        </div>

        <div className="rounded-xl border-2 border-dark-ink bg-white p-5">
          <p className="text-xs font-medium uppercase tracking-wider text-dark-ink/65">
            Interventions (Redact / Block)
          </p>
          <p className="mt-2 font-display text-3xl font-bold text-dark-ink">0</p>
          <p className="mt-1 text-xs text-dark-ink/70">Enforced policies active in Phase 5</p>
        </div>

        <div className="rounded-xl border-2 border-dark-ink bg-white p-5">
          <p className="text-xs font-medium uppercase tracking-wider text-dark-ink/65">
            Avg Checkpoint Latency
          </p>
          <p className="mt-2 font-display text-3xl font-bold text-dark-ink">—</p>
          <p className="mt-1 text-xs text-dark-ink/70">Measured once traffic flows</p>
        </div>
      </section>

      {/* Checkpoint Pipeline Standby Strip */}
      <section
        aria-label="Security checkpoint stages"
        className="space-y-3 rounded-xl border-2 border-dark-ink bg-white p-5"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Activity className="h-4 w-4 text-dark-ink" aria-hidden="true" />
            <h2 className="font-display text-base font-semibold text-dark-ink">
              Security Checkpoint Pipeline
            </h2>
          </div>
          <Badge variant="chalk">Standby</Badge>
        </div>

        <ol className="grid gap-2 sm:grid-cols-5">
          {CHECKPOINT_STAGES.map((stage) => (
            <li
              key={stage}
              className="rounded-lg border border-dark-ink/25 bg-chalk px-3 py-2.5 text-xs font-medium text-dark-ink"
            >
              {stage}
            </li>
          ))}
        </ol>
      </section>

      {/* Recent Security Events Empty State */}
      <section aria-label="Recent security events" className="space-y-3">
        <h2 className="font-display text-lg font-semibold text-dark-ink">
          Recent Security Events
        </h2>
        <EmptyState
          icon={ListFilter}
          title="No security events recorded yet"
          description="Sieve records sanitized metadata only—never raw prompts or secrets. Events will appear here after gateway and audit endpoints are enabled."
          phaseLabel="Phases 2 & 5"
        />
      </section>
    </div>
  )
}
