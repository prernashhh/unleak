import { queryOptions, useQuery } from '@tanstack/react-query'
import { API_BASE_URL } from './health'

export type Decision = 'allow' | 'redact' | 'block' | 'error'

export interface Summary {
  request_id: string
  request_number: number
  created_at: string
  source: 'gateway' | 'playground'
  incomplete: boolean
  decision: Decision
  provider_type: 'mock' | 'groq'
  latency_ms: number
  status_code: number
}

export interface RequestPage {
  workspace_name: string
  items: Summary[]
  total: number
}

interface Finding {
  stage: string
  category: string
  severity: string
  match_count: number
  action_taken: string
  confidence: number | null
}

interface Detail extends Summary {
  findings: Finding[]
  matched_policy_ids: string[]
  reason_codes: string[]
  stage_timings: Record<string, { status: string; duration_ms: number }>
}

export type Inspection = Detail & { categories: [string, number][] }

export const categoryLabels = new Map(Object.entries({
  API_KEY: 'API key', AWS_ACCESS_KEY: 'AWS access key ID', GITHUB_TOKEN: 'GitHub token',
  PRIVATE_KEY: 'Private key', BEARER_TOKEN: 'Bearer token', PASSWORD: 'Password assignment',
  PROMPT_INJECTION: 'Prompt injection', EMAIL_ADDRESS: 'Email address', CREDIT_CARD: 'Credit card',
  PERSON: 'Person name', LOCATION: 'Location', PHONE_NUMBER: 'Phone number',
}))

export const stages = new Map(Object.entries({
  validation: 'Request validation', provider_resolution: 'Provider selection', policy_load: 'Policy loading',
  request_content: 'Content inspection', request_injection: 'Prompt injection screening',
  request_policy: 'Request policy', provider: 'Provider call',
  response_inspection: 'Response inspection', response_policy: 'Response policy',
}))

export const idPattern = /^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/i
export const count = (n: number) => Number.isSafeInteger(n) && n >= 0

export class ConsoleDenied extends Error {}

export async function read<T>(path: string, signal: AbortSignal): Promise<T> {
  const response = await fetch(`${API_BASE_URL}/api/v1/${path}`, {
    signal, cache: 'no-store', headers: { Accept: 'application/json' },
  })
  if (response.status === 403) throw new ConsoleDenied()
  if (!response.ok) throw new Error('Console data unavailable')
  return response.json()
}

export function summary(row: Summary): Summary {
  const { request_id, request_number, created_at, source, incomplete, decision, provider_type, latency_ms, status_code } = row
  if (!['gateway', 'playground'].includes(source) || typeof incomplete !== 'boolean' || !idPattern.test(request_id) || !Number.isFinite(Date.parse(created_at))
    || !['mock', 'groq'].includes(provider_type) || !['allow', 'redact', 'block', 'error'].includes(decision)
    || !count(request_number) || !request_number || !count(latency_ms) || !count(status_code) || status_code < 100 || status_code > 599) {
    throw new Error('Invalid request metadata')
  }
  return { request_id, request_number, created_at, source, incomplete, decision, provider_type, latency_ms, status_code }
}

export const pageSize = 10

export function useRequests(filters: URLSearchParams, enabled: boolean) {
  const params = new URLSearchParams(filters)
  params.set('page_size', String(pageSize))
  return useQuery({
    queryKey: ['requests', params.toString()],
    enabled,
    queryFn: async ({ signal }) => {
      const page = await read<RequestPage>(`requests?${params}`, signal)
      if (typeof page.workspace_name !== 'string' || !count(page.total)) throw new Error('Invalid page')
      return { workspace_name: page.workspace_name, total: page.total, items: page.items.map(summary) }
    },
    retry: false,
    refetchInterval: 30_000,
  })
}

export type Trace = Pick<Detail, 'findings' | 'stage_timings' | 'matched_policy_ids' | 'reason_codes'>

export function parseTrace(data: Trace) {
  const categories = new Map<string, number>()
  const findings = data.findings.map(({ category, match_count, stage, severity, action_taken, confidence }) => {
    if (!/^[A-Z][A-Z0-9_]{0,63}$/.test(category) || !count(match_count) || !match_count) {
      throw new Error('Invalid finding')
    }
    categories.set(category, (categories.get(category) ?? 0) + match_count)
    if (!['low', 'medium', 'high', 'critical'].includes(severity)
      || !['redacted', 'flagged', 'blocked'].includes(action_taken)
      || (confidence !== null && (!Number.isFinite(confidence) || confidence < 0 || confidence > 1))) {
      throw new Error('Invalid finding')
    }
    return { category, match_count, stage, severity, action_taken, confidence }
  })
  const stage_timings: Detail['stage_timings'] = {}
  for (const name of stages.keys()) {
    const timing = data.stage_timings[name]
    if (!timing) continue
    const { status, duration_ms } = timing
    if (!['ok', 'error', 'allow', 'redact', 'block'].includes(status) || !count(duration_ms)) {
      throw new Error('Invalid stage')
    }
    stage_timings[name] = { status, duration_ms }
  }
  return {
    categories: [...categories], findings, stage_timings,
    reason_codes: data.reason_codes.filter(code => /^[a-z_]{1,64}$/.test(code)),
    matched_policy_ids: data.matched_policy_ids.filter(value => idPattern.test(value)),
  }
}

export function requestOptions(id: string) {
  return queryOptions({
    queryKey: ['request-detail', id],
    queryFn: async ({ signal }): Promise<Inspection> => {
      if (!idPattern.test(id)) throw new Error('Invalid inspection ID')
      const data = await read<Detail>(`requests/${id}`, signal)
      const row = summary(data)
      if (row.request_id !== id) throw new Error('Mismatched inspection')
      return { ...row, ...parseTrace(data) }
    },
    retry: false,
    refetchInterval: query => query.state.data?.incomplete ? 5000 : false,
  })
}
