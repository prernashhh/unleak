import { Check, CircleAlert, CircleSlash, LoaderCircle, ScanEye, Unplug } from 'lucide-react'
import { Badge } from '@/components/ui/badge'

const states = {
  checking: { label: 'Checking gateway', variant: 'ice', icon: LoaderCircle },
  online: { label: 'Gateway online', variant: 'lime', icon: Check },
  offline: { label: 'Gateway offline', variant: 'orange', icon: Unplug },
  allow: { label: 'Allow', variant: 'lime', icon: Check },
  redact: { label: 'Redact', variant: 'ice', icon: ScanEye },
  block: { label: 'Block', variant: 'orange', icon: CircleSlash },
  error: { label: 'Error', variant: 'orange', icon: CircleAlert },
} as const

export function Status({ state }: { state: keyof typeof states }) {
  const { label, variant, icon: Icon } = states[state]
  return (
    <Badge variant={variant} role="status">
      <Icon className="size-3.5" aria-hidden />{label}
    </Badge>
  )
}
