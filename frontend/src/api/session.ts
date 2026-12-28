import { QueryClient, useQuery } from '@tanstack/react-query'
import { createContext, useContext } from 'react'

import { API_BASE_URL } from './health'

export const googleMode = import.meta.env.VITE_GOOGLE_MODE === true
export const sessionUrl = API_BASE_URL + '/api/v1/session'
export const passwordAuth = import.meta.env.VITE_PASSWORD_AUTH === true
export const trustedApi = API_BASE_URL === 'http://localhost:8000'
export const sessionClient = new QueryClient()
const client = sessionClient
const key = ['member-session']
let expired = false

export interface Member {
  user_id: string
  workspace_id: string
  workspace_name: string
  email: string
  role: 'owner' | 'editor' | 'viewer'
  csrf_token: string
  idle_expires_at: string
  absolute_expires_at: string
}

export const MemberContext = createContext<Member | null>(null)
export const useMember = () => useContext(MemberContext)

async function bootstrap(signal: AbortSignal): Promise<Member | null> {
  if (!trustedApi) throw new Error('Check the local API address.')
  const response = await fetch(sessionUrl, {
    credentials: 'include', cache: 'no-store', redirect: 'error', signal,
  })
  if (response.status === 401) {
    if (client.getQueryData(key)) expired = true
    return null
  }
  if (!response.ok) throw new Error('Session unavailable')
  const m: Member = await response.json()
  if (!m || ![m.email, m.workspace_name, m.user_id, m.workspace_id].every(v => typeof v === 'string' && v)
    || !['owner', 'editor', 'viewer'].includes(m.role)
    || typeof m.csrf_token !== 'string' || !/^[a-f0-9]{64}$/.test(m.csrf_token)
    || !Number.isFinite(Date.parse(m.idle_expires_at)) || !Number.isFinite(Date.parse(m.absolute_expires_at))) {
    throw new Error('Invalid session')
  }
  expired = false
  return m
}

export function useSession() {
  const session = useQuery({
    queryKey: key, queryFn: ({ signal }) => bootstrap(signal),
    enabled: googleMode, retry: false, networkMode: 'always',
    refetchOnWindowFocus: true,
  }, client)
  return { ...session, expired }
}

function clearSession(didExpire: boolean) {
  expired = didExpire
  void client.cancelQueries({ queryKey: key })
  client.setQueryData(key, null)
}

export async function consoleFetch(path: string, options: RequestInit) {
  const url = API_BASE_URL + '/api/v1/' + path
  if (!googleMode) return fetch(url, options)
  const session = client.getQueryData<Member>(key)
  if (!trustedApi || !session) throw new Error('Sign in required')
  const headers = new Headers(options.headers)
  if (options.method && options.method !== 'GET') headers.set('X-Unleak-CSRF', session.csrf_token)
  const response = await fetch(url, {
    ...options, headers, credentials: 'include', redirect: 'error', cache: 'no-store',
  })
  if (session.csrf_token !== client.getQueryData<Member>(key)?.csrf_token) {
    throw new Error('Session changed')
  }
  if (response.status === 401) clearSession(true)
  if (response.status === 403) void client.invalidateQueries({ queryKey: key })
  return response
}

export async function logout() {
  const response = await consoleFetch('session', { method: 'DELETE' })
  if (!response.ok && response.status !== 401) throw new Error('Sign out failed')
  clearSession(false)
}
