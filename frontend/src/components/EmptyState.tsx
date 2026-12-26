import { CircleAlert, LoaderCircle, type LucideIcon } from 'lucide-react'
import type { ReactNode } from 'react'
import { Button } from '@/components/ui/button'

interface EmptyStateProps {
  icon: LucideIcon
  title: string
  description: string
  action?: ReactNode
}

export function EmptyState({ icon: Icon, title, description, action }: EmptyStateProps) {
  return (
    <div className="surface flex flex-col items-start gap-4 p-6 sm:flex-row sm:items-center sm:p-8">
      <span className="grid size-12 shrink-0 place-items-center rounded-2xl bg-ice-blue text-dark-ink">
        <Icon className="size-6" strokeWidth={1.8} aria-hidden />
      </span>
      <div className="flex-1">
        <h2 className="text-lg font-bold">{title}</h2>
        <p className="mt-1 max-w-xl text-sm leading-relaxed text-muted">{description}</p>
      </div>
      {action}
    </div>
  )
}

export function LoadingState({ label }: { label: string }) {
  return (
    <div role="status" className="surface space-y-4 p-6">
      <p className="flex items-center gap-3 font-medium">
        <LoaderCircle className="size-5 animate-spin" aria-hidden />{label}
      </p>
      <div aria-hidden className="space-y-2 motion-safe:animate-pulse">
        {['w-full', 'w-5/6', 'w-2/3'].map(width => <div key={width} className={'h-3 rounded-full bg-subtle ' + width} />)}
      </div>
    </div>
  )
}

export function ErrorState({ onRetry, denied = false }: { onRetry: () => void; denied?: boolean }) {
  return (
    <div role="alert">
      <EmptyState icon={CircleAlert} title={denied ? 'Console access denied' : 'Unable to load this view'}
        description={denied
          ? 'Open the console from a trusted local address.'
          : 'Check your gateway connection.'}
        action={<Button onClick={onRetry}>Try again</Button>} />
    </div>
  )
}
