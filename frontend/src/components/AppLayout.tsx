import { BookOpen, FlaskConical, LayoutGrid, ListFilter, SlidersHorizontal } from 'lucide-react'
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom'
import { useMutation } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'

import { googleMode, logout, useMember, type Member } from '@/api/session'
import { Button, ButtonLink } from '@/components/ui/button'
import { ThemeToggle } from '@/components/ThemeToggle'
import { cn } from '@/lib/utils'

const navigation = [
  { to: googleMode ? '/overview' : '/', label: 'Overview', icon: LayoutGrid },
  { to: '/requests', label: 'Requests', icon: ListFilter },
  { to: '/policies', label: 'Policies', icon: SlidersHorizontal },
  { to: '/playground', label: 'Playground', icon: FlaskConical },
  { to: '/quickstart', label: 'Quickstart', icon: BookOpen },
]

function Account({ member }: { member: Member }) {
  const [open, setOpen] = useState(false)
  const root = useRef<HTMLDivElement>(null)
  const trigger = useRef<HTMLButtonElement>(null)
  const signOut = useMutation({ mutationFn: logout, retry: false, networkMode: 'always' })
  useEffect(() => {
    if (!open) return
    function outside(event: Event) {
      if (!root.current?.contains(event.target as Node)) setOpen(false)
    }
    document.addEventListener('pointerdown', outside)
    document.addEventListener('focusin', outside)
    return () => {
      document.removeEventListener('pointerdown', outside)
      document.removeEventListener('focusin', outside)
    }
  }, [open])
  return (
    <div className="relative" ref={root} onKeyDown={event => {
      if (event.key === 'Escape') {
        setOpen(false)
        trigger.current?.focus()
      }
    }}>
      <button ref={trigger} type="button" aria-label="Account" aria-expanded={open}
        onClick={() => setOpen(!open)}
        className="grid size-10 cursor-pointer place-items-center rounded-full bg-electric-lime font-display text-lg font-bold text-dark-ink transition hover:brightness-95">
        {Array.from(member.email)[0].toUpperCase()}
      </button>
      {open && <div className="surface absolute top-full right-0 z-30 mt-3 max-h-[70dvh] w-[min(19rem,85vw)] space-y-3 overflow-y-auto p-4 text-sm shadow-lg">
        <p className="font-semibold [overflow-wrap:anywhere]">{member.email}</p>
        <p className="text-muted [overflow-wrap:anywhere]">{member.workspace_name} · <span className="capitalize">{member.role}</span></p>
        {member.role === 'owner' && <ButtonLink className="w-full" to="/api-keys" onClick={() => setOpen(false)}>
          API Keys
        </ButtonLink>}
        <Button className="w-full" onClick={() => signOut.mutate()} disabled={signOut.isPending}>
          {signOut.isPending ? 'Signing out…' : 'Sign out'}
        </Button>
        {signOut.isError && <span role="alert">Could not confirm sign-out. Try again.</span>}
      </div>}
    </div>
  )
}

export function AppLayout() {
  const member = useMember()
  // Opening a request keeps the same section, so the list is not remounted.
  const section = useLocation().pathname.split('/')[1]
  return (
    <>
      <a href="#main-content" className="sr-only focus:not-sr-only focus:fixed focus:z-50 focus:bg-electric-lime focus:p-3 focus:text-dark-ink">
        Skip to main content
      </a>
      <header className="sticky top-0 z-20 border-b border-line bg-canvas/90 backdrop-blur max-sm:static">
        <div className="shell flex flex-wrap items-center justify-between gap-y-3 py-3.5 lg:py-5">
          <Link to={googleMode ? '/overview' : '/'} className="flex items-center gap-2 font-display text-[1.8rem] font-bold tracking-[-0.055em]">
            <img src="/favicon.svg" alt="" width="36" height="38" /> Unleak
          </Link>
          <nav aria-label="Primary" className="order-last grid w-full grid-cols-5 sm:gap-1 xl:order-none xl:flex xl:w-auto">
            {navigation.map(({ to, label, icon: Icon }) => (
              <NavLink key={to} to={to === '/' && section === 'overview' ? '/overview' : to} end={to === '/'}
                className={({ isActive }) => cn(
                  'group flex min-h-11 flex-col items-center justify-center gap-1 rounded-xl py-2 text-[0.625rem] font-semibold transition active:scale-95 min-[370px]:text-xs sm:flex-row sm:gap-2 sm:rounded-full sm:text-sm xl:px-3',
                  isActive ? 'bg-electric-lime text-dark-ink' : 'text-muted hover:bg-ink/10 hover:text-ink',
                )}>
                <Icon className="size-[17px] transition-transform motion-safe:group-hover:-translate-y-0.5" aria-hidden />{label}
              </NavLink>
            ))}
          </nav>
          <div className="flex items-center gap-1">
            <ThemeToggle />
            {member ? <Account member={member} /> : <ButtonLink to="/sign-in" variant="lime" size="sm">Sign in</ButtonLink>}
          </div>
        </div>
      </header>
      <main id="main-content" tabIndex={-1} className="shell py-6 focus:outline-none sm:py-9">
        <div key={section} className="page-enter">
          <Outlet />
        </div>
      </main>
    </>
  )
}
