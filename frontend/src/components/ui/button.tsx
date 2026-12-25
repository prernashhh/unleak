import { cva, type VariantProps } from 'class-variance-authority'
import type { ButtonHTMLAttributes } from 'react'
import { Link, type LinkProps } from 'react-router-dom'

import { cn } from '@/lib/utils'

const buttonVariants = cva(
  'inline-flex items-center justify-center gap-2 rounded-full border border-transparent font-semibold text-sm transition duration-200 cursor-pointer active:scale-[0.98] disabled:pointer-events-none disabled:opacity-50',
  {
    variants: {
      variant: {
        primary: 'bg-forest text-white hover:bg-dark-ink focus-visible:outline-forest',
        lime: 'bg-electric-lime text-dark-ink hover:bg-white focus-visible:outline-white',
        outline: 'border-dark-ink bg-white text-dark-ink hover:bg-chalk',
        ghost: 'text-dark-ink hover:bg-dark-ink/5',
      },
      size: {
        sm: 'h-8 px-3 text-xs',
        md: 'min-h-11 px-5',
      },
    },
    defaultVariants: {
      variant: 'outline',
      size: 'md',
    },
  },
)

export function ButtonLink({ variant, size, className, ...props }: LinkProps & VariantProps<typeof buttonVariants>) {
  return <Link className={cn(buttonVariants({ variant, size }), className)} {...props} />
}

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
