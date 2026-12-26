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

export const providers = { mock: 'Local mock provider', groq: 'Groq' }

export const reasons = new Map(Object.entries({
  no_enabled_policy: 'No policy enabled', invalid_policy: 'Invalid policy',
  invalid_findings: 'Invalid inspection results', no_match: 'No matching rule',
  credential_block: 'Credential blocked', credential_redact: 'Credential redacted',
  pii_block: 'Personal data blocked', pii_redact: 'Personal data redacted',
  pii_allow: 'Personal data allowed', injection_block: 'Prompt injection blocked',
  injection_allow: 'Prompt injection allowed',
}))
