import { queryOptions, useQuery } from '@tanstack/react-query'
import { API_BASE_URL } from './health'

export type Decision = 'allow' | 'redact' | 'block' | 'error'

interface Summary {
  request_id: string
  created_at: string
  source: 'gateway'
  decision: Decision
  provider_type: 'mock' | 'groq'
  latency_ms: number
  status_code: number
}

interface RequestPage {
  items: Summary[]
  total: number
}

interface Overview {
  total_requests: number
  redacted_requests: number
  blocked_requests: number
  average_latency_ms: number | null
}

export type Inspection = Summary & { categories: [string, number][]; uncertain: boolean }

interface Detail extends Summary {
  findings: { category: string; match_count: number }[]
  stage_timings: Record<string, { status: string; duration_ms: number }>
}

const idPattern = /^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/i
const count = (n: number) => Number.isSafeInteger(n) && n >= 0

export class ConsoleDenied extends Error {}

async function read<T>(path: string, signal: AbortSignal): Promise<T> {
  const response = await fetch(`${API_BASE_URL}/api/v1/${path}`, {
    signal, cache: 'no-store', headers: { Accept: 'application/json' },
  })
  if (response.status === 403) throw new ConsoleDenied()
  if (!response.ok) throw new Error('Console data unavailable')
  return response.json()
}

function summary(row: Summary): Summary {
  const { request_id, created_at, source, decision, provider_type, latency_ms, status_code } = row
  if (source !== 'gateway' || !idPattern.test(request_id) || !Number.isFinite(Date.parse(created_at))
    || !['mock', 'groq'].includes(provider_type) || !['allow', 'redact', 'block', 'error'].includes(decision)
    || !count(latency_ms) || !count(status_code) || status_code < 100 || status_code > 599) {
    throw new Error('Invalid request metadata')
  }
  return { request_id, created_at, source, decision, provider_type, latency_ms, status_code }
}

async function allowedCount(signal: AbortSignal) {
  const page = await read<RequestPage>('requests?source=gateway&decision=allow&page_size=1', signal)
  if (!count(page.total)) throw new Error('Invalid decision count')
  return page.total
}

export function useOverview() {
  return useQuery({
    queryKey: ['overview'],
    queryFn: async ({ signal }) => {
      // Bracket the aggregate with the allow count. The error list itself includes reservations.
      const before = await allowedCount(signal).catch(() => null)
      const data = await read<Overview>('overview', signal)
      const { total_requests: total, blocked_requests: block, redacted_requests: redact,
        average_latency_ms: average } = data
      if (![total, block, redact].every(count) || block + redact > total
        || (average === null ? total !== 0 : !Number.isFinite(average) || average < 0)) {
        throw new Error('Invalid overview')
      }
      const remainder = total - block - redact
      const after = remainder && before !== null ? await allowedCount(signal).catch(() => null) : null
      const allow = remainder === 0 ? 0 : before !== null && before <= remainder && before === after ? before : null
      return { total, block, redact, average, allow, failed: allow === null ? null : remainder - allow }
    },
    retry: false,
    refetchInterval: 30_000,
  })
}

export function useActivity(days: number) {
  return useQuery({
    queryKey: ['gateway-activity', days],
    queryFn: async ({ signal }) => {
      const params = new URLSearchParams({ source: 'gateway', page_size: '5' })
      if (days) params.set('start', new Date(Date.now() - days * 86_400_000).toISOString())
      const page = await read<RequestPage>(`requests?${params}`, signal)
      return page.items.filter(row => row.source === 'gateway').slice(0, 5).map(summary)
    },
    retry: false,
    refetchInterval: 30_000,
  })
}

export function requestOptions(id: string) {
  return queryOptions({
    queryKey: ['gateway-detail', id],
    queryFn: async ({ signal }): Promise<Inspection> => {
      if (!idPattern.test(id)) throw new Error('Invalid inspection ID')
      const data = await read<Detail>(`requests/${id}`, signal)
      const row = summary(data)
      if (row.request_id !== id) throw new Error('Mismatched inspection')
      const categories = new Map<string, number>()
      for (const { category, match_count } of data.findings) {
        if (!/^[A-Z][A-Z0-9_]{0,63}$/.test(category) || !count(match_count) || !match_count) {
          throw new Error('Invalid finding')
        }
        categories.set(category, (categories.get(category) ?? 0) + match_count)
      }
      // A reservation and a terminal 503 share the same public status. Only a recorded
      // failure or a completed provider stage proves that such a row has progressed.
      const stages = data.stage_timings
      const uncertain = row.decision === 'error' && row.status_code === 503 &&
        !stages.provider && !Object.values(stages).some(stage => stage.status === 'error')
      return { ...row, categories: [...categories], uncertain }
    },
    retry: false,
    refetchInterval: query => query.state.data?.uncertain ? 30_000 : false,
  })
}
