import { cva, type VariantProps } from 'class-variance-authority'
import type { ButtonHTMLAttributes } from 'react'

import { cn } from '@/lib/utils'

const buttonVariants = cva(
  'inline-flex items-center justify-center gap-2 rounded-lg border-2 border-dark-ink font-medium text-sm transition-colors cursor-pointer focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-dark-ink disabled:pointer-events-none disabled:opacity-50',
  {
    variants: {
      variant: {
        primary: 'bg-dark-ink text-white hover:bg-dark-ink/90',
        lime: 'bg-electric-lime text-dark-ink hover:bg-electric-lime/85',
        outline: 'bg-white text-dark-ink hover:bg-chalk',
        ghost: 'border-transparent bg-transparent text-dark-ink hover:bg-white/70',
      },
      size: {
        sm: 'h-8 px-3 text-xs',
        md: 'h-10 px-4',
      },
    },
    defaultVariants: {
      variant: 'outline',
      size: 'md',
    },
  },
)

export interface ButtonProps
  extends ButtonHTMLAttributes<HTMLButtonElement>,
    VariantProps<typeof buttonVariants> {}

export function Button({ className, variant, size, type = 'button', ...props }: ButtonProps) {
  return (
    <button
      type={type}
      className={cn(buttonVariants({ variant, size }), className)}
      {...props}
    />
  )
}
