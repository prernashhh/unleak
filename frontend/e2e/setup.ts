import { execFileSync } from 'node:child_process'
import { randomUUID } from 'node:crypto'

export default function setup() {
  const project = 'sieve-e2e-' + randomUUID()
  function compose(...args: string[]) {
    execFileSync('docker', ['compose', '-p', project, '-f', 'e2e/compose.yaml', ...args], { stdio: 'inherit' })
  }
  const cleanup = () => compose('down')
  try {
    const images = process.env.SIEVE_E2E_OFFLINE === '1' ? ['--no-build', '--pull', 'never'] : ['--build']
    compose('up', ...images, '--wait', '--wait-timeout', '180')
    // Keep the disposable gateway token inside the isolated container.
    compose('exec', '-T', 'api', 'python', '-c', `
import subprocess
import httpx

cli = ['python', '-m', 'app.workspaces.cli']
key = subprocess.run([*cli, 'create', 'browser-test'], capture_output=True, text=True, check=True)
try:
    with httpx.Client(base_url='http://127.0.0.1:18001', timeout=30, trust_env=False) as client:
        for _ in range(11):
            response = client.post('/v1/chat/completions',
                headers={'Authorization': 'Bearer ' + key.stdout.strip()},
                json={'model': 'mock-echo-v1', 'messages': [
                    {'role': 'user', 'content': 'Summarize modular architecture boundaries.'}]})
            response.raise_for_status()
finally:
    subprocess.run([*cli, 'revoke', key.stderr.strip().split()[-1]], check=True)
`)
    return cleanup
  } catch (error) {
    cleanup()
    throw error
  }
}
