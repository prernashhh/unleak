import { FlaskConical, LayoutGrid, ListFilter, RefreshCw, SlidersHorizontal } from 'lucide-react'
import { Link, NavLink, Outlet } from 'react-router-dom'

import { useHealthQuery } from '@/api/health'
import { Status } from '@/components/Status'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'

const navigation = [
  { to: '/', label: 'Overview', icon: LayoutGrid },
  { to: '/requests', label: 'Requests', icon: ListFilter },
  { to: '/policies', label: 'Policies', icon: SlidersHorizontal },
  { to: '/playground', label: 'Playground', icon: FlaskConical },
]

function Connection() {
  const health = useHealthQuery()
  const state = health.isPaused || health.isError ? 'offline' : health.isPending ? 'checking' : 'online'
  return (
    <div className="flex items-center gap-1">
      <Status state={state} />
      <Button variant="ghost" size="sm" className="size-10 p-0"
        aria-label="Refresh backend connection status" title="Refresh backend connection status"
        onClick={() => void health.refetch()} disabled={health.isFetching}>
        <RefreshCw className={cn('size-4', health.isFetching && 'animate-spin')} aria-hidden />
      </Button>
    </div>
  )
}

export function AppLayout() {
  return (
    <>
      <a href="#main-content" className="sr-only focus:not-sr-only focus:fixed focus:z-50 focus:bg-electric-lime focus:p-3">
        Skip to main content
      </a>
      <header className="border-b border-line">
        <div className="shell flex flex-wrap items-center justify-between gap-y-3 py-3.5 lg:py-5">
          <Link to="/" className="flex items-center gap-2 font-display text-[1.8rem] font-bold tracking-[-0.055em]">
            <img src="/favicon.svg" alt="" width="36" height="38" /> Sieve
          </Link>
          <nav aria-label="Primary" className="order-last grid w-full grid-cols-4 gap-1 lg:order-none lg:flex lg:w-auto">
            {navigation.map(({ to, label, icon: Icon }) => (
              <NavLink key={to} to={to} end={to === '/'}
                className={({ isActive }) => cn(
                  'flex min-h-11 flex-col items-center justify-center gap-1 rounded-xl py-2 text-[0.7rem] font-semibold transition-colors sm:flex-row sm:gap-2 sm:rounded-full sm:px-4 sm:text-sm',
                  isActive ? 'bg-electric-lime' : 'text-muted hover:bg-dark-ink/5 hover:text-dark-ink',
                )}>
                <Icon className="size-[17px]" aria-hidden />{label}
              </NavLink>
            ))}
          </nav>
          <Connection />
        </div>
      </header>
      <main id="main-content" tabIndex={-1} className="shell py-6 focus:outline-none sm:py-9">
        <Outlet />
      </main>
    </>
  )
}
