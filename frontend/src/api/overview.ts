import { useQuery } from '@tanstack/react-query'
import { count, read, summary, type RequestPage } from './requests'

interface Overview {
  total_requests: number
  completed_requests: number
  incomplete_requests: number
  failed_requests: number
  allowed_requests: number
  groq_replies: number
  redacted_requests: number
  blocked_requests: number
  average_latency_ms: number | null
}

export function useOverview() {
  return useQuery({
    queryKey: ['overview'],
    queryFn: async ({ signal }) => {
      const data = await read<Overview>('overview', signal)
      const { total_requests: total, blocked_requests: block, redacted_requests: redact,
        average_latency_ms: average, allowed_requests: allowed, groq_replies: replies } = data
      if (![total, block, redact].every(count) || block + redact > total
        || (average === null ? total !== 0 : !Number.isFinite(average) || average < 0)) {
        throw new Error('Invalid overview')
      }
      const remainder = total - block - redact
      const allow = count(allowed) && allowed <= remainder ? allowed : null
      const groqReplies = count(replies) && replies <= total ? replies : null
      const { completed_requests: completed, incomplete_requests: incomplete, failed_requests: failed } = data
      if (![completed, incomplete, failed].every(count) || allow === null
        || completed !== allow + redact || total !== completed + block + failed) {
        return { total, block, redact, average, allow, groqReplies, failed: null, completed: null, incomplete: null }
      }
      return { total, block, redact, average, allow, groqReplies, failed, completed, incomplete }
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
