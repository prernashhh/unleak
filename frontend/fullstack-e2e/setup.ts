import { execFileSync } from 'node:child_process'
import { randomUUID } from 'node:crypto'

export default function setup() {
  const project = 'unleak-auth-' + randomUUID()
  function compose(...args: string[]) {
    execFileSync('docker', ['compose', '-p', project, '-f', 'fullstack-e2e/compose.yaml', ...args], { stdio: 'inherit' })
  }
  const cleanup = () => compose('down')
  try {
    const images = process.env.UNLEAK_E2E_OFFLINE === '1' ? ['--no-build', '--pull', 'never'] : ['--build']
    compose('up', ...images, '--wait', '--wait-timeout', '180')
    return cleanup
  } catch (error) {
    cleanup()
    throw error
  }
}
