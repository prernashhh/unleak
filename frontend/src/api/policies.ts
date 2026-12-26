import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { API_BASE_URL } from './health'
import { read } from './requests'

export const rules = {
  credential: { label: 'Credentials', actions: ['block', 'redact'] },
  pii: { label: 'Personal data', actions: ['redact', 'block', 'allow'] },
  injection: { label: 'Prompt injection', actions: ['block', 'allow'] },
} as const

export type Category = keyof typeof rules
export const categories = Object.keys(rules) as Category[]

type Rule<K extends Category> = { enabled: boolean; action: typeof rules[K]['actions'][number] }

export interface PolicyConfig {
  name: string
  description: string | null
  is_enabled: boolean
  priority: number
  inspect_response: boolean
  credential: Rule<'credential'>
  pii: Rule<'pii'>
  injection: Rule<'injection'> & { threshold: number }
}

export interface Policy {
  id: string
  config: PolicyConfig
}

export const defaults: PolicyConfig = {
  name: '', description: null, is_enabled: true, priority: 100, inspect_response: true,
  credential: { enabled: true, action: 'block' },
  pii: { enabled: true, action: 'redact' },
  injection: { enabled: true, action: 'block', threshold: 0.5 },
}

export type Change =
  | { method: 'POST'; body: PolicyConfig }
  | { method: 'PUT'; id: string; body: PolicyConfig }
  | { method: 'PATCH'; id: string; body: Pick<PolicyConfig, 'is_enabled'> }
  | { method: 'DELETE'; id: string }

const key = ['policies'] as const

export function usePolicies() {
  return useQuery({
    queryKey: key,
    queryFn: ({ signal }) => read<Policy[]>('policies', signal),
    staleTime: 0,
    retry: false,
  })
}

class PolicyError extends Error {
  readonly status: number

  constructor(status: number) {
    super('Policy change rejected')
    this.status = status
  }
}

export function changeError(error: Error): string {
  if (error instanceof PolicyError) {
    switch (error.status) {
      case 403: return 'Console access denied. Check your local connection and frontend origin.'
      case 404: return 'This policy no longer exists. Close the dialog and refresh the list.'
      case 409: return 'Policy conflict. Use a unique name and keep at least one enabled policy that checks credentials or personal data on responses.'
      case 422: return 'Check the policy name, priority, enabled rules and threshold.'
    }
  }
  return 'Could not confirm this change. Refresh the policy list before trying again.'
}

async function writePolicy(change: Change) {
  const path = 'id' in change ? '/' + encodeURIComponent(change.id) : ''
  const response = await fetch(`${API_BASE_URL}/api/v1/policies${path}`, {
    method: change.method,
    redirect: 'error',
    ...('body' in change && {
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(change.body),
    }),
  })
  if (!response.ok) throw new PolicyError(response.status)
}

export function usePolicyChange() {
  const cache = useQueryClient()
  return useMutation({
    mutationFn: writePolicy,
    retry: false,
    // Refresh even after a conflict or lost connection. Never infer the new security state.
    onSettled: () => cache.invalidateQueries({ queryKey: key }),
  })
}
