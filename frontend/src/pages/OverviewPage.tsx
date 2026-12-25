import { ArrowRight, ArrowUpRight, Fingerprint, GitBranch, Radar, ScanLine, SlidersHorizontal } from 'lucide-react'
import { Link } from 'react-router-dom'

import { useHealthQuery } from '@/api/health'
import { GuardianMascot } from '@/components/GuardianMascot'
import { OverviewDashboard } from '@/components/OverviewDashboard'
import { ButtonLink } from '@/components/ui/button'

const stages = [
  { icon: ScanLine, name: 'Request inspection', detail: 'Check the gateway key, workspace and request format.' },
  { icon: Fingerprint, name: 'Privacy detection', detail: 'Find personal data like email addresses.' },
  { icon: Radar, name: 'Threat screening', detail: 'Look for credentials and signs of prompt injection.' },
  { icon: SlidersHorizontal, name: 'Policy evaluation', detail: 'Apply workspace rules. Blocking takes priority over redaction.' },
  { icon: GitBranch, name: 'Forwarding decision', detail: 'Forward permitted text and inspect the reply.' },
]

function CheckpointGuide() {
  return (
    <section aria-labelledby="checkpoint-title" className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="checkpoint-title" className="text-lg font-bold min-[380px]:text-2xl">Security checkpoint</h2>
        <Link to="/policies" className="inline-flex items-center gap-1 py-2 text-sm font-semibold hover:underline">
          View policies <ArrowUpRight className="size-4" aria-hidden />
        </Link>
      </div>
      <ol className="surface grid gap-5 px-6 py-7 md:grid-cols-5 md:gap-0 md:px-3 md:py-8">
        {stages.map(({ icon: Icon, name, detail }, index) => (
          <li key={name} className="relative flex gap-4 md:flex-col md:items-center md:gap-3 md:px-3 md:text-center">
            {index < stages.length - 1 && (
              <span aria-hidden className="absolute top-12 -bottom-5 left-6 border-l border-dashed border-dark-ink/35 md:top-6 md:bottom-auto md:left-[calc(50%+2rem)] md:w-[calc(100%-4rem)] md:border-t md:border-l-0" />
            )}
            <span className="grid size-12 shrink-0 place-items-center rounded-full border border-dark-ink bg-ice-blue">
              <Icon className="size-6" strokeWidth={1.7} aria-hidden />
            </span>
            <div>
              <h3 className="font-bold tracking-tight">{name}</h3>
              <p className="mt-1 text-sm leading-relaxed text-muted">{detail}</p>
            </div>
          </li>
        ))}
      </ol>
    </section>
  )
}

export function OverviewPage() {
  const health = useHealthQuery()
  return (
    <div className="space-y-9">
      <section className="flex items-center justify-between overflow-hidden rounded-[1.75rem] bg-forest px-5 py-6 text-chalk sm:px-[5%] sm:py-3">
        <div className="shrink-0 sm:py-4">
          <div className="hidden items-center gap-2 text-xs font-semibold tracking-[.15em] uppercase sm:flex">
            <span className="h-0.5 w-7 bg-electric-lime" />AI security gateway
          </div>
          <h1 className="mb-3 text-[clamp(1.55rem,7vw,2.5rem)] leading-[1.02] font-bold tracking-[-.055em] sm:mt-3 sm:text-[clamp(2rem,4vw,3rem)]">
            Think freely.<br /><span className="text-electric-lime">Share safely.</span>
          </h1>
          <ButtonLink to="/playground" variant="lime" className="group mt-1 px-3 text-xs sm:px-5 sm:text-sm">
            Open Playground <ArrowRight aria-hidden className="size-4 transition-transform group-hover:translate-x-1" />
          </ButtonLink>
        </div>
        <div className="w-1/2 max-w-[22rem]">
          <GuardianMascot />
        </div>
      </section>
      <OverviewDashboard />
      <CheckpointGuide />
      <footer className="flex flex-wrap justify-between gap-3 border-t border-line py-4 text-sm text-muted">
        <span>{health.isSuccess && !health.isPaused
          ? `${health.data.service} · v${health.data.version} · ${health.data.environment}`
          : 'Sieve · AI security gateway'}</span>
        <Link to="/requests" className="inline-flex items-center gap-2 font-semibold text-forest hover:underline">
          View requests <ArrowRight className="size-4" aria-hidden />
        </Link>
      </footer>
    </div>
  )
}
