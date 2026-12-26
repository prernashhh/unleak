// Synthetic examples only. Playground records metadata and never calls a provider.
const samples = [
  ['Ordinary question', 'Summarize modular architecture boundaries.', 'allow'],
  ['Example email', 'The contact address for the library newsletter is reader@example.org.', 'redact'],
  ['Fake credential', 'ghp_' + 'Q'.repeat(36), 'block'],
  ['Overlapping rules', 'Email synthetic.audit@example.org', 'block'],
]

for (const [name, prompt, baseline] of samples) {
  const response = await fetch('http://127.0.0.1:8000/api/v1/playground/inspect', {
    method: 'POST',
    redirect: 'error',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ prompt }),
  })
  if (!response.ok) throw new Error('Playground inspection failed with HTTP ' + response.status)
  const result = await response.json()
  console.log(name + ' | baseline: ' + baseline + ' | actual: ' + result.decision)
  console.log('Findings:', result.findings.map(item => item.category).join(', ') || 'none')
  if (result.sanitized_output) console.log('Masked preview:', result.sanitized_output)
  console.log('Details: http://localhost:5173/requests/' + result.request_id + '\n')
}
