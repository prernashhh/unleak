import { useQueryClient } from '@tanstack/react-query'
import { LoaderCircle, ScanLine } from 'lucide-react'
import { useEffect, useRef, useState, type FormEvent } from 'react'

import { useSearchParams } from 'react-router-dom'
import { samples } from '@/lib/samples'
import { inspect, InspectionError, type Result } from '@/api/playground'
import { PlaygroundCheckpoint } from '@/components/PlaygroundCheckpoint'
import { Button } from '@/components/ui/button'

const characterLimit = 16384

export function PlaygroundPage() {
  const cache = useQueryClient()
  const active = useRef<AbortController | null>(null)
  const [params] = useSearchParams()
  const [prompt, setPrompt] = useState(() => samples.find(sample => sample.id === params.get('sample'))?.input ?? '')
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')
  const [result, setResult] = useState<Result | null>(null)
  const length = Array.from(prompt).length
  const tooLong = length > characterLimit

  useEffect(() => () => active.current?.abort(), [])

  // Stacked layouts put the result below the form, so bring it into view.
  const output = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!result || window.matchMedia('(min-width: 64rem)').matches) return
    const still = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    output.current?.scrollIntoView({ behavior: still ? 'auto' : 'smooth', block: 'start' })
  }, [result])

  function edit(value: string) {
    setPrompt(value)
    setResult(null)
    setError('')
  }

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (active.current || !prompt.trim() || tooLong) return
    const controller = new AbortController()
    active.current = controller
    setPending(true)
    setError('')
    setResult(null)
    // Keep prompt and preview out of query and mutation caches.
    try {
      const data = await inspect(prompt, controller.signal)
      if (!controller.signal.aborted) setResult(data)
    } catch (cause) {
      if (!controller.signal.aborted) setError(cause instanceof InspectionError
        ? cause.message : 'No verified result. Check your connection and try again.')
    } finally {
      active.current = null
      if (!controller.signal.aborted) setPending(false)
      void cache.invalidateQueries({ queryKey: ['requests'] })
    }
  }

  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-4xl font-bold">Playground</h1>
        <p className="mt-2 text-muted">Test workspace policies locally without forwarding prompts.</p>
      </header>
      <div className="grid items-start gap-5 lg:grid-cols-2">
        <form className="surface min-w-0 p-5 sm:p-6" onSubmit={submit} autoComplete="off">
          <fieldset disabled={pending} className="min-w-0 space-y-4">
            <legend className="mb-2 text-xl font-bold">Sample prompts</legend>
            <div className="flex flex-wrap gap-2">
              {samples.map(({ label, input: value }) => (
                <Button key={label} size="sm" aria-pressed={prompt === value}
                  className="aria-pressed:bg-electric-lime aria-pressed:text-dark-ink aria-pressed:hover:bg-electric-lime" onClick={() => edit(value)}>{label}</Button>
              ))}
            </div>
            <div>
              <div className="mb-2 flex items-center justify-between gap-2">
                <label htmlFor="prompt" className="font-semibold">Prompt</label>
                <span id="counter" className="text-xs text-muted tabular-nums">{length.toLocaleString()} / {characterLimit.toLocaleString()}</span>
              </div>
              <textarea id="prompt" rows={6} value={prompt} onChange={event => edit(event.target.value)}
                onKeyDown={event => {
                  if (event.key !== 'Enter' || !(event.ctrlKey || event.metaKey)) return
                  event.preventDefault()
                  event.currentTarget.form?.requestSubmit()
                }}
                className="block w-full resize-y rounded-2xl border border-control bg-subtle p-4"
                placeholder="Enter a fictional prompt" required spellCheck={false}
                autoCorrect="off" autoCapitalize="off" aria-invalid={tooLong} aria-describedby="counter guidance" />
              <p id="guidance" className="mt-2 text-sm leading-relaxed text-muted">
                Use synthetic data only. Limit 2,048 tokens. Only metadata is saved. Press Ctrl+Enter to inspect.
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <Button type="submit" variant="primary" disabled={pending || !prompt.trim() || tooLong}>
                {pending ? <LoaderCircle size={18} className="animate-spin" aria-hidden /> : <ScanLine size={18} aria-hidden />}
                {pending ? 'Inspecting…' : error ? 'Try again' : 'Inspect prompt'}
              </Button>
              <Button variant="ghost" onClick={() => edit('')}>Clear</Button>
            </div>
          </fieldset>
          {(error || tooLong) && <p role="alert" className="mt-4 border-l-4 border-safety-orange pl-3 text-sm">
            {tooLong ? 'Shorten the prompt to 16,384 characters or fewer.' : error}
          </p>}
        </form>
        <div ref={output} className="min-w-0">
          <PlaygroundCheckpoint result={result} pending={pending} failed={!!error} />
        </div>
      </div>
    </div>
  )
}
