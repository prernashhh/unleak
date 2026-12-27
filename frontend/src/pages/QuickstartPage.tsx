import { Check, Copy } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'

import { googleMode } from '@/api/session'
import { Button } from '@/components/ui/button'

const create = `$gatewayKey = docker compose exec -T backend python -m app.workspaces.cli create quickstart
if ($LASTEXITCODE -ne 0 -or -not $gatewayKey) { throw "Key creation failed" }`

export const mockRequest = `$body = @{
  model = 'mock-echo-v1'
  messages = @(@{
    role = 'user'
    content = 'Summarize modular architecture boundaries.'
  })
  stream = $false
} | ConvertTo-Json -Depth 4

$params = @{
  Method = 'Post'
  Uri = 'http://127.0.0.1:8000/v1/chat/completions'
  MaximumRedirection = 0
  ContentType = 'application/json'
  Headers = @{ Authorization = "Bearer $gatewayKey" }
  Body = $body
}
try {
  $reply = Invoke-RestMethod @params
  $reply.object
} finally {
  Remove-Variable params
}`

const revoke = `$keyId = Read-Host 'Key ID (UUID)'
docker compose exec -T backend python -m app.workspaces.cli revoke $keyId
Remove-Variable gatewayKey`

export function Example({ code, label, shell = 'PowerShell' }: { code: string; label: string; shell?: string }) {
  const [feedback, setFeedback] = useState('')
  async function copy() {
    try {
      await navigator.clipboard.writeText(code)
      setFeedback('Copied')
    } catch {
      setFeedback('Select the code to copy manually.')
    }
  }
  return (
    <div className="min-w-0 overflow-hidden rounded-2xl border border-line bg-dark-ink p-4 text-white sm:p-5">
      <div className="mb-3 flex flex-wrap items-center gap-2 text-xs">
        <span className="mr-auto">{shell}</span>
        <span role="status">{feedback}</span>
        <Button size="sm" variant="lime" onClick={copy} aria-label={'Copy ' + label}>{feedback === 'Copied'
          ? <Check key="done" size={14} className="swap-in" aria-hidden />
          : <Copy size={14} aria-hidden />}Copy</Button>
      </div>
      <pre className="text-sm leading-relaxed break-words whitespace-pre-wrap"><code>{code}</code></pre>
    </div>
  )
}

export function QuickstartPage() {
  return (
    <article className="space-y-8 leading-relaxed">
      <header>
        <h1 className="text-4xl font-bold">Quickstart</h1>
        <p className="mt-3 max-w-2xl text-muted">Send a local gateway request and review it in Overview.
          For a keyless example, use {googleMode || import.meta.env.MODE === 'site'
            ? <Link to="/demo" className="font-semibold underline">the demo</Link>
            : <Link to="/playground" className="font-semibold underline">Playground</Link>}.</p>
      </header>
      <section className="grid items-start gap-4 border-t border-line pt-6 lg:grid-cols-[minmax(16rem,1fr)_minmax(0,2fr)] lg:gap-10">
        <div className="space-y-3">
          <h2 className="text-xl font-bold">1. Create a workspace key</h2>
          {googleMode ? <p>Sign in as a workspace owner and open Account → API Keys. Create a temporary key with the mock provider enabled and external forwarding off.</p>
          : <><p>Use the seeded local workspace with the mock provider, gateway pepper configured and external forwarding off.
            Run all three steps from the repository root in one private PowerShell session with tracing off.</p>
          <p>Keep the full key ID for step 3. Keep the secret in the shell variable or a server-side secret store.</p></>}
        </div>
        {googleMode ? <p>In a private PowerShell 7 session, enter <code>$gatewayKey = Read-Host -MaskInput</code> and paste the key at the prompt. Keep it out of scripts and logs.</p>
          : <Example code={create} label="key creation" />}
      </section>
      <section className="grid items-start gap-4 border-t border-line pt-6 lg:grid-cols-[minmax(16rem,1fr)_minmax(0,2fr)] lg:gap-10">
        <div className="space-y-3">
          <h2 className="text-xl font-bold">2. Send a text request</h2>
          <p>Use the workspace key for Bearer authentication. The gateway accepts non-streaming text messages.</p>
          <p>A successful call returns <code>chat.completion</code>. Review the decision and timings in {import.meta.env.MODE === 'site'
            ? 'your local Requests page' : <Link className="font-semibold underline" to="/requests?source=gateway">Requests</Link>}.</p>
        </div>
        <Example code={mockRequest} label="gateway request" />
      </section>
      <section className="grid items-start gap-4 border-t border-line pt-6 lg:grid-cols-[minmax(16rem,1fr)_minmax(0,2fr)] lg:gap-10">
        <div className="space-y-3">
          <h2 className="text-xl font-bold">3. Revoke the test key</h2>
        </div>
        {googleMode ? <p>Revoke the temporary key under Account → API Keys. Run <code>Remove-Variable gatewayKey</code> and clear the clipboard.</p>
          : <Example code={revoke} label="key revocation" />}
      </section>
      <aside className="border-t border-line pt-5">
        <h2 className="text-xl font-bold">External forwarding</h2>
        <p className="mt-2 max-w-3xl">The mock provider runs locally. Groq requires server configuration, a provider credential and explicit activation.
          Permitted text can then leave your machine and incur charges.</p>
      </aside>
    </article>
  )
}
