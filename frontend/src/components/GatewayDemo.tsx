import { AppWindow, ArrowRight, Cpu, Fingerprint, KeyRound, Play, Radar, SlidersHorizontal } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'

import { samples } from '@/lib/samples'
import { GettingStarted } from '@/components/GettingStarted'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'

const stations = [
  ['Application', AppWindow],
  ['Credentials', KeyRound],
  ['Personal data', Fingerprint],
  ['Injection', Radar],
  ['Policy', SlidersHorizontal],
  ['Model', Cpu],
] as const

export function GatewayDemo() {
  const [sample, setSample] = useState(samples[0])
  const [run, setRun] = useState(0)
  const blocked = sample.action === 'Block'
  const last = blocked ? 4 : 5
  return (
    <section aria-labelledby="demo-title">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-x-3">
            <h2 id="demo-title" className="text-2xl font-bold">Gateway demo</h2>
            <GettingStarted />
          </div>
          <p className="mt-1 text-sm text-muted">Simulation with example rules. No requests are sent or saved.</p>
        </div>
        <div className="flex flex-wrap gap-1" role="group" aria-label="Demo input">
          {samples.map(example => (
            <Button key={example.id} variant="ghost" size="sm" aria-pressed={sample === example}
              className="aria-pressed:bg-primary aria-pressed:text-on-primary aria-pressed:hover:bg-primary"
              onClick={() => { setSample(example); setRun(0) }}>{example.id === 'email' ? 'Personal data' : example.label}</Button>
          ))}
        </div>
      </div>
      <div className="mt-5 flex flex-wrap items-center justify-between gap-3 border-y border-line py-3">
        <p className="min-w-0 text-sm [overflow-wrap:anywhere]"><strong className="mr-3">Sample input</strong>{sample.input}</p>
        <Button variant="primary" onClick={() => setRun(value => value + 1)}>
          <Play size={15} aria-hidden />{run ? 'Replay demo' : 'Run demo'}
        </Button>
      </div>
      <ol key={run} className="grid py-6 sm:grid-cols-6">
        {stations.map(([label, Icon], index) => {
          const reached = run > 0 && index <= last
          const matched = index === sample.match
          const description = index === 0 ? 'Request' : index === 5 ? (blocked ? 'Skipped' : 'Forwarded')
            : index === 4 ? sample.action : matched ? 'Detected' : 'Clear'
          const delay = index * 480
          return (
            <li key={label} className="relative flex min-h-16 items-center gap-3 sm:flex-col sm:gap-2 sm:text-center">
              {index < 5 && <span aria-hidden className={cn(
                'absolute top-1/2 left-6 h-full border-l border-ink/30 sm:top-6 sm:left-1/2 sm:h-0 sm:w-full sm:border-t sm:border-l-0',
                index === 4 && blocked && run && 'border-dashed',
              )}>
                {reached && index < last && <span className="demo-packet" style={{
                  animationDelay: delay + 210 + 'ms',
                  backgroundColor: index === 4 && sample.action === 'Redact' ? 'var(--color-ice-blue)' : undefined,
                }} />}
              </span>}
              <span className={cn('relative grid size-12 shrink-0 place-items-center overflow-hidden rounded-full border border-accent bg-surface',
                reached && 'demo-reveal text-dark-ink', reached && (matched || index === 4) &&
                (blocked ? 'bg-safety-orange' : sample.match === -1 ? 'bg-electric-lime' : 'bg-ice-blue'),
                reached && !matched && index !== 4 && 'bg-electric-lime',
              )} style={{ animationDelay: delay + 'ms' }}>
                <Icon size={22} strokeWidth={1.7} aria-hidden />
                {reached && index > 0 && index < 4 && <span className="demo-scan" style={{ animationDelay: delay + 'ms' }} />}
              </span>
              <span className="text-sm font-semibold">{label}</span>
              <span className="ml-auto min-h-5 text-xs text-muted sm:ml-0">
                {!!run && <span className="demo-label" style={{ animationDelay: Math.min(index, last) * 480 + 160 + 'ms' }}>{description}</span>}
              </span>
            </li>
          )
        })}
      </ol>
      <div className="flex flex-wrap items-baseline justify-between gap-4 border-t border-line py-4 text-sm">
        <div role="status" className="min-w-0 flex-[1_1_32rem] empty:hidden">
          {!!run && <dl key={run} className="demo-label grid gap-x-4 gap-y-1 sm:grid-cols-[auto_1fr] sm:gap-y-2"
            style={{ animationDelay: last * 480 + 160 + 'ms' }}>
            <dt className="font-semibold">Detection</dt>
            <dd>{sample.finding}</dd>
            <dt className="mt-2 font-semibold sm:mt-0">Decision</dt>
            <dd><strong>{sample.action}.</strong> {sample.reason}</dd>
            <dt className="mt-2 font-semibold sm:mt-0">Reaches the model</dt>
            <dd className="[overflow-wrap:anywhere]">{blocked ? 'Nothing is forwarded.' : sample.output ?? sample.input}</dd>
          </dl>}
        </div>
        <Link className="inline-flex items-center gap-1 font-semibold underline underline-offset-4"
          to={'/playground?sample=' + sample.id}>
          Test in Playground <ArrowRight size={16} aria-hidden />
        </Link>
      </div>
    </section>
  )
}
