import { ArrowUpRight, Check, CircleSlash, ScanEye } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'

import { checkpoints, type Result } from '@/api/playground'
import { Findings, MatchedPolicies } from '@/components/Inspection'
import { requestName } from '@/lib/labels'
import { GuardianMascot } from '@/components/GuardianMascot'
import { Status } from '@/components/Status'

export function PlaygroundCheckpoint({ result, pending, failed }: {
  result: Result | null
  pending: boolean
  failed: boolean
}) {
  const decision = result?.decision
  // The reaction class is removed after it plays, so hovering can restart the wave.
  const token = result ? result.request_id : failed ? 'failed' : null
  const [settled, setSettled] = useState<string | null>(null)
  const reacting = token !== null && token !== settled
  useEffect(() => {
    if (token === null) return
    const timer = window.setTimeout(() => setSettled(token), 700)
    return () => window.clearTimeout(timer)
  }, [token])
  const DecisionIcon = decision === 'block' ? CircleSlash : decision === 'redact' ? ScanEye : Check
  const decisionColor = decision === 'block' ? 'bg-safety-orange' : decision === 'redact' ? 'bg-ice-blue' : 'bg-electric-lime'
  return (
    <section aria-label="Security checkpoint" className="surface min-w-0 overflow-hidden">
      <div className="flex items-center justify-between gap-2 bg-forest px-5 py-3 text-white sm:px-6">
        <div>
          <h2 className="text-xl font-bold">Security checkpoint</h2>
          <div aria-live="polite" className="mt-2 text-sm">
            {result ? <Status state={result.decision} /> : pending ? 'Inspecting locally…' : failed ? <Status state="error" /> : 'Ready for a prompt'}
          </div>
        </div>
        <div className="w-1/3 max-w-32">
          <div key={result?.request_id} className={!reacting ? '' : failed || result?.decision === 'block' ? 'guardian-alert' : 'guardian-nod'}>
            <GuardianMascot />
          </div>
        </div>
      </div>
      <ol className="relative mx-5 my-4 text-sm sm:mx-6">
        {checkpoints.map(([key, label], index) => (
          <li key={key} className="relative flex items-center gap-3 py-2.5 before:absolute before:top-1/2 before:left-3.5 before:h-full before:border-l before:border-line last:before:hidden">
            <span className="relative grid size-7 shrink-0 place-items-center rounded-full bg-subtle text-xs font-bold">
              {index + 1}
              {result && <span key={result.request_id} style={{ animationDelay: index * 220 + 'ms' }}
                className={'checkpoint-step absolute inset-0 grid place-items-center rounded-full text-dark-ink ' + (key === 'request_policy' ? decisionColor : 'bg-electric-lime')}>
                {key === 'request_policy' ? <DecisionIcon size={16} aria-label={decision} /> : <Check size={16} aria-label="Completed" />}
              </span>}
            </span>
            <span className="flex-1 font-medium">{label}</span>
            {result && <span className="text-muted tabular-nums">{result.stage_timings[key].duration_ms} ms</span>}
          </li>
        ))}
      </ol>
      {result && <div className="space-y-4 border-t border-line p-5 text-sm sm:p-6">
        <Findings items={result.findings} />
        {result.preview && <div className="rounded-2xl border-l-4 border-ice-blue bg-subtle p-4">
          <h3 className="font-bold">Masked preview</h3>
          <p className="mt-2 max-h-40 overflow-auto break-all">{result.preview}</p>
        </div>}
        {!!result.matched_policy_ids.length && <MatchedPolicies ids={result.matched_policy_ids} />}
        <Link to={'/requests/' + result.request_id} className="inline-flex items-center gap-1 font-bold underline underline-offset-4">
          View {requestName(result.request_number)} in Requests <ArrowUpRight size={16} aria-hidden />
        </Link>
      </div>}
    </section>
  )
}
