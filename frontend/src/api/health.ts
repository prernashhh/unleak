import { useQuery } from '@tanstack/react-query'

export interface HealthResponse {
  status: 'ok'
  service: string
  version: string
  environment: string
}

export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL?.replace(/\/$/, '') || 'http://127.0.0.1:8000'

export async function fetchHealth(signal?: AbortSignal): Promise<HealthResponse> {
  const response = await fetch(`${API_BASE_URL}/health`, {
    method: 'GET',
    headers: { Accept: 'application/json' },
    signal,
  })

  if (!response.ok) {
    throw new Error(`Health check failed (${response.status})`)
  }

  const data = (await response.json()) as Partial<HealthResponse>
  if (data.status !== 'ok' || typeof data.service !== 'string') {
    throw new Error('Unexpected health response shape')
  }

  return {
    status: 'ok',
    service: data.service,
    version: typeof data.version === 'string' ? data.version : 'unknown',
    environment: typeof data.environment === 'string' ? data.environment : 'unknown',
  }
}

export function useHealthQuery() {
  return useQuery({
    queryKey: ['gateway-health'],
    queryFn: ({ signal }) => fetchHealth(signal),
    refetchInterval: 30_000,
    retry: 1,
  })
}
