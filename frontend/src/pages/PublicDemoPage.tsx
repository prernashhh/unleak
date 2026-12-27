import { ArrowLeft, ArrowRight, ScanLine } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'

import { googleMode, passwordAuth, trustedApi } from '@/api/session'
import { GuardianMascot } from '@/components/GuardianMascot'
import { ThemeToggle } from '@/components/ThemeToggle'
import { Button, ButtonLink } from '@/components/ui/button'
import { inspectDemo, presets } from '@/lib/publicDemo'
import { samples } from '@/lib/samples'

export function PublicDemoPage() {
  const [selected, select] = useState(presets[0])
  const [result, show] = useState<ReturnType<typeof inspectDemo>>()
  const [warning, warn] = useState('')
  const home = googleMode ? '/' : '/welcome'
  const sample = samples.find(item => item.id === selected.id)!
  const decision = result?.sample?.action
  const color = decision === 'Block' ? 'bg-safety-orange' : decision === 'Redact' ? 'bg-ice-blue' : 'bg-electric-lime'

  function inspect() {
    const next = inspectDemo(selected.id)
    warn(next.error ?? '')
    if (!next.error) show(next)
  }

  return <div className="mx-auto max-w-6xl px-4 pb-12 sm:px-8">
    <title>Unleak | Synthetic demo</title>
    <header className="flex items-center gap-3 border-b border-line py-4">
      <Link to={home} className="mr-auto flex items-center gap-2 font-display text-xl font-bold">
        <img src="/favicon.svg" width="30" height="32" alt="" /> Unleak
      </Link>
      <ThemeToggle />
      <ButtonLink to={home} className="px-3"><ArrowLeft size={16} aria-hidden />Exit demo</ButtonLink>
    </header>
    <main>
      <div className="flex items-center justify-between gap-6 py-7 sm:py-10">
        <div>
          <p className="mb-3 inline-block rounded-full bg-ice-blue px-3 py-1 text-xs font-bold tracking-wider text-dark-ink uppercase">Synthetic demo</p>
          <h1 className="text-4xl font-bold md:text-5xl">What reaches the model?</h1>
          <p className="mt-3 max-w-xl leading-relaxed text-muted">Choose a preset and run a simulated inspection. All examples stay in this tab. No live detector, provider or workspace is used.</p>
        </div>
        <div aria-hidden className="hidden w-52 shrink-0 rounded-3xl bg-forest md:block"><GuardianMascot /></div>
      </div>
      <div role="group" aria-label="Synthetic presets" className="mb-5 grid grid-cols-2 gap-2 md:grid-cols-4">
        {presets.map(item => <Button key={item.id} variant={selected === item ? 'primary' : 'outline'}
          className="px-2" aria-pressed={selected === item} onClick={() => {
            if (item === selected) return
            select(item)
            show(undefined)
            warn('')
          }}>{item.label}</Button>)}
      </div>
      <div className="grid overflow-hidden rounded-3xl border border-line bg-surface md:grid-cols-2">
        <section className="flex flex-col gap-5 p-5 sm:p-8">
          <h2 className="text-xl font-bold">Original request</h2>
          <code className="min-h-24 rounded-2xl bg-subtle p-4 text-sm leading-relaxed wrap-anywhere">{sample.input}</code>
          <Button variant="primary" className="mt-auto self-start" onClick={inspect}>
            <ScanLine size={18} aria-hidden />{decision ? 'Run again' : 'Run inspection'}
          </Button>
          <p className="text-sm text-muted">One run per second, up to 60 per hour in this tab.</p>
          {warning && <p role="alert">{warning}</p>}
        </section>
        <section aria-label="Simulation result" aria-live="polite" aria-atomic="true" className="bg-forest p-5 text-white sm:p-8">
          <h2 className="mb-4 flex flex-wrap items-center gap-3 text-xl font-bold">Policy decision
            {decision && <span className={'rounded-full px-3 py-1 text-base text-dark-ink ' + color}>{decision}</span>}
          </h2>
          {result?.sample ? <div className="page-enter space-y-4 text-sm leading-relaxed">
            <p><strong className="block text-ice-blue">Finding</strong>{result.sample.finding}</p>
            <p>{result.sample.reason} {selected.id === 'injection' && 'Real classifiers can make mistakes.'}</p>
            <p><strong className="block text-ice-blue">Model input</strong><code className="wrap-anywhere">{result.output ?? 'Nothing forwarded'}</code></p>
            <p className="border-t border-white/30 pt-4 font-semibold">{result.output ? 'Would reach the provider' : 'Stopped before the provider'}</p>
            <p>Simulated reply · {result.reply ?? 'No reply'}</p>
          </div> : <p className="text-sm leading-relaxed">Run the inspection to see the finding, the example rule and what would reach the provider.</p>}
        </section>
      </div>
      <section className="mt-8 flex flex-wrap items-center justify-between gap-5">
        <div><h2 className="text-2xl font-bold">Try your own rules</h2>
          <p className="mt-2 text-muted">Demo results stay separate from your account.</p></div>
        {googleMode && trustedApi ? <ButtonLink variant="primary" to={passwordAuth ? '/create-account' : '/sign-in'}>
          {passwordAuth ? 'Create an account' : 'Continue with Google'} <ArrowRight size={16} aria-hidden />
        </ButtonLink> : <p>Registration unavailable in this configuration.</p>}
      </section>
    </main>
  </div>
}
