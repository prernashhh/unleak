import { RefreshCw } from 'lucide-react'
import { useState } from 'react'

import { Button, type ButtonProps } from '@/components/ui/button'
import { cn } from '@/lib/utils'

// The icon finishes a whole turn for every accepted click and keeps turning while busy.
export function RefreshButton({ busy, disabled, onClick, children, ...props }: ButtonProps & { busy: boolean }) {
  const [turning, setTurning] = useState(false)
  return (
    <Button {...props} disabled={disabled || busy || turning}
      onClick={event => { setTurning(true); onClick?.(event) }}>
      {children}
      <RefreshCw aria-hidden className={cn('size-4', (busy || turning) && 'animate-spin')}
        onAnimationIteration={() => { if (!busy) setTurning(false) }}
        // Reduced motion cuts the animation to one instant run, which only fires "end".
        onAnimationEnd={() => setTurning(false)} />
    </Button>
  )
}
