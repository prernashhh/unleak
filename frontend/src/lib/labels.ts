// Display only. Routes, cache keys and record comparisons always use the full ID.
export function requestName(number: number) {
  return 'Request ' + String(number).padStart(3, '0')
}

export function workspaceName(name: string) {
  return name === 'Local Default' ? 'Local workspace' : name
}

export function policyName(name: string) {
  return name === 'default-baseline' ? 'Default protection' : name
}

export function providerActivity(row: import('@/api/requests').Inspection) {
  if (row.provider_type === 'mock') return 'Local mock provider'
  if (row.incomplete) return 'Groq delivery unknown'
  const status = row.stage_timings.provider?.status
  if (!status) return 'Not sent to Groq'
  return status === 'ok' ? 'Groq replied' : 'Groq call failed'
}

export const reasons = new Map(Object.entries({
  gateway_rate_limited: 'Gateway forwarding limit reached', provider_rate_limited: 'Provider quota or rate limit reached',
  provider_timeout: 'Provider timeout', provider_unavailable: 'Provider unavailable',
  provider_error: 'Provider request failed', invalid_provider_response: 'Invalid provider response',
  no_enabled_policy: 'No policy enabled', invalid_policy: 'Invalid policy',
  invalid_findings: 'Invalid inspection results', no_match: 'No matching rule',
  credential_block: 'Credential blocked', credential_redact: 'Credential redacted',
  pii_block: 'Personal data blocked', pii_redact: 'Personal data redacted',
  pii_allow: 'Personal data allowed', injection_block: 'Prompt injection blocked',
  injection_allow: 'Prompt injection allowed',
}))
