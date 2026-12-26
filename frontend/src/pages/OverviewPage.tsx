import { ArrowRight } from 'lucide-react'

import { GuardianMascot } from '@/components/GuardianMascot'
import { OverviewDashboard } from '@/components/OverviewDashboard'
import { ButtonLink } from '@/components/ui/button'
import { GatewayDemo } from '@/components/GatewayDemo'

export function OverviewPage() {
  return (
    <div className="space-y-9">
      <section className="flex items-center justify-between overflow-hidden rounded-[1.75rem] bg-forest px-5 py-6 text-white sm:px-[5%] sm:py-3">
        <div className="shrink-0 sm:py-4">
          <div className="hidden items-center gap-2 text-xs font-semibold tracking-[.15em] uppercase sm:flex">
            <span className="h-0.5 w-7 bg-electric-lime" />AI security gateway
          </div>
          <h1 className="mb-3 text-[clamp(1.55rem,7vw,2.5rem)] leading-[1.02] font-bold tracking-[-.055em] sm:mt-3 sm:text-[clamp(2rem,4vw,3.75rem)]">
            Think freely.<br /><span className="text-electric-lime">Share safely.</span>
          </h1>
          <ButtonLink to="/playground" variant="lime" className="group mt-1 px-3 text-xs sm:px-5 sm:text-sm">
            Open Playground <ArrowRight aria-hidden className="size-4 transition-transform group-hover:translate-x-1" />
          </ButtonLink>
        </div>
        <div className="w-1/2 max-w-[22rem] 2xl:max-w-[26rem]">
          <GuardianMascot />
        </div>
      </section>
      <GatewayDemo />
      <OverviewDashboard />
    </div>
  )
}
