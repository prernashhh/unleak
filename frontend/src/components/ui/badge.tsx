import { cva, type VariantProps } from 'class-variance-authority'
import type { HTMLAttributes } from 'react'

import { cn } from '@/lib/utils'

const badgeVariants = cva(
  'inline-flex items-center gap-1.5 rounded-full border border-dark-ink px-2.5 py-0.5 text-xs font-medium tracking-tight',
  {
    variants: {
      variant: {
        lime: 'bg-electric-lime text-dark-ink',
        ice: 'bg-ice-blue text-dark-ink',
        orange: 'bg-safety-orange text-dark-ink',
        chalk: 'bg-chalk text-dark-ink',
        white: 'bg-white text-dark-ink',
      },
    },
    defaultVariants: {
      variant: 'chalk',
    },
  },
)

export interface BadgeProps
  extends HTMLAttributes<HTMLSpanElement>,
    VariantProps<typeof badgeVariants> {}

export function Badge({ className, variant, ...props }: BadgeProps) {
  return <span className={cn(badgeVariants({ variant }), className)} {...props} />
}
