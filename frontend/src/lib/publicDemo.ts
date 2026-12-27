import { samples } from './samples'

const labels = {
  clean: 'Normal request',
  credential: 'Credentials',
  email: 'Personal data',
  injection: 'Prompt injection',
}

export const presets = Object.entries(labels).map(([id, label]) => ({ id, label }))
const quotaKey = 'unleak.demo.times'
const hour = 3_600_000
const capacity = 60
let memory: number[] = []

// Local UI throttle only. No server resource or account is allocated.
function reserve(now: number) {
  let times = memory
  try {
    const raw = sessionStorage.getItem(quotaKey)
    if (raw && raw.length <= 1024) {
      const stored = JSON.parse(raw)
      if (Array.isArray(stored) && stored.length <= capacity && stored.every(Number.isSafeInteger)
        && stored.length >= memory.length) times = stored
    }
  } catch { /* Private browsing can disable storage. */ }
  times = times.filter(t => t > now - hour && t <= now).sort((a, b) => a - b)
  if (times.length >= capacity) return 'Demo limit reached. Try again in ' +
    Math.ceil((times[0] + hour - now) / 60_000) + ' min.'
  if (times.some(t => now - t < 1000)) return 'Wait one second between inspections.'
  memory = [...times, now]
  try { sessionStorage.setItem(quotaKey, JSON.stringify(memory)) } catch { /* Keep the in-memory limit. */ }
}

// Accept identifiers only. Unknown fixtures or incomplete redactions never produce output.
export function inspectDemo(id: string) {
  const sample = samples.find(item => item.id === id)
  if (!sample || !presets.some(p => p.id === id) || sample.input.length > 128
    || (sample.action === 'Redact' && (!sample.output || sample.output.length > 128))) {
    return { error: 'Example unavailable.' } as const
  }
  const error = reserve(Date.now())
  if (error) return { error } as const
  const output = sample.action === 'Allow' ? sample.input : sample.action === 'Redact' ? sample.output : undefined
  return { sample, output, reply: output ? 'OK' : undefined } as const
}
