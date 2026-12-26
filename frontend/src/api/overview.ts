import { useQuery } from '@tanstack/react-query'
import { count, read, summary, type RequestPage } from './requests'

interface Overview {
  total_requests: number
  redacted_requests: number
  blocked_requests: number
  average_latency_ms: number | null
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
      // Bracket the aggregate with the allow count. Avoid combining counts from different snapshots.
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
