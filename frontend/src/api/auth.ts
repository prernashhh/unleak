import { API_BASE_URL } from './health'

export interface AuthResult {
  status: number
  code?: string
}

export async function authRequest(
  path: 'login' | 'register' | 'verify-email', body: Record<string, string>,
): Promise<AuthResult> {
  const response = await fetch(API_BASE_URL + '/api/v1/auth/' + path, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
    credentials: 'include', cache: 'no-store', redirect: 'error',
  })
  if (response.ok) return { status: response.status }
  const error = await response.json().catch(() => null)
  return { status: response.status, code: error?.error?.code }
}
