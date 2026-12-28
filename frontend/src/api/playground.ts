import { consoleFetch } from './session'
import { categoryLabels, count, idPattern, parseTrace, type Trace } from './requests'

export const checkpoints = [
  ['validation', 'Validate prompt'],
  ['policy_load', 'Load workspace policies'],
  ['request_content', 'Scan personal data and credentials'],
  ['request_injection', 'Screen for prompt injection'],
  ['request_policy', 'Apply rules'],
] as const

interface ResponseBody extends Trace {
  request_id: string
  request_number: number
  source: 'playground'
  decision: 'allow' | 'block' | 'redact'
  sanitized_output: string | null
}

export class InspectionError extends Error {}

export async function inspect(prompt: string, signal: AbortSignal) {
  const response = await consoleFetch('playground/inspect', {
    method: 'POST', signal, cache: 'no-store', redirect: 'error',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ prompt }),
  })
  if (response.status === 403) throw new InspectionError('Use the trusted local console to run an inspection.')
  if ([400, 413, 422].includes(response.status)) throw new InspectionError('This prompt cannot be inspected. Shorten it or split it into smaller parts.')
  if (response.status === 503) throw new InspectionError('The gateway is busy or unavailable. Wait a few seconds, then try again.')
  if (!response.ok) throw new InspectionError('Inspection unavailable. Check the gateway or try a shorter prompt.')

  const data: ResponseBody = await response.json()
  const { request_id, request_number, decision, sanitized_output } = data
  const trace = parseTrace(data)
  if (!count(request_number) || !request_number || data.source !== 'playground' || typeof request_id !== 'string' || !idPattern.test(request_id)
    || !['allow', 'redact', 'block'].includes(decision)
    || checkpoints.some(([key]) => trace.stage_timings[key]?.status !== (key === 'request_policy' ? decision : 'ok'))
    || !data.matched_policy_ids.every(id => typeof id === 'string' && idPattern.test(id))) {
    throw new InspectionError('Could not verify the inspection result.')
  }

  // The API masks even unaffected text. Never render a free-text response.
  let preview = null
  if (decision === 'redact' && typeof sanitized_output === 'string') {
    const remainder = sanitized_output.replace(/\[REDACTED:([A-Z_]+)\]/g, (token, category) =>
      categoryLabels.has(category) && trace.categories.some(([key]) => key === category) ? '' : token)
    if (remainder.length < sanitized_output.length && /^•*$/.test(remainder)) preview = sanitized_output
  }
  return { request_id, request_number, decision, preview, ...trace }
}

export type Result = Awaited<ReturnType<typeof inspect>>
