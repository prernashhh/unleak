import { BookOpen, FlaskConical, LayoutGrid, ListFilter, SlidersHorizontal } from 'lucide-react'
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom'

import { useHealthQuery } from '@/api/health'
import { Status } from '@/components/Status'
import { RefreshButton } from '@/components/ui/refresh-button'
import { ThemeToggle } from '@/components/ThemeToggle'
import { cn } from '@/lib/utils'

const navigation = [
  { to: '/', label: 'Overview', icon: LayoutGrid },
  { to: '/requests', label: 'Requests', icon: ListFilter },
  { to: '/policies', label: 'Policies', icon: SlidersHorizontal },
  { to: '/playground', label: 'Playground', icon: FlaskConical },
  { to: '/quickstart', label: 'Quickstart', icon: BookOpen },
]

function Connection() {
  const health = useHealthQuery()
  const state = health.isPaused || health.isError ? 'offline' : health.isPending ? 'checking' : 'online'
  return (
    <div className="flex items-center gap-1">
      <Status state={state} />
      <RefreshButton variant="ghost" size="sm" className="size-10 p-0" busy={health.isFetching}
        aria-label="Refresh backend connection status" title="Refresh backend connection status"
        onClick={() => void health.refetch()} />
    </div>
  )
}

export function AppLayout() {
  // Opening a request keeps the same section, so the list is not remounted.
  const section = useLocation().pathname.split('/')[1]
  return (
    <>
      <a href="#main-content" className="sr-only focus:not-sr-only focus:fixed focus:z-50 focus:bg-electric-lime focus:p-3 focus:text-dark-ink">
        Skip to main content
      </a>
      <header className="sticky top-0 z-20 border-b border-line bg-canvas/90 backdrop-blur max-sm:static">
        <div className="shell flex flex-wrap items-center justify-between gap-y-3 py-3.5 lg:py-5">
          <Link to="/" className="flex items-center gap-2 font-display text-[1.8rem] font-bold tracking-[-0.055em]">
            <img src="/favicon.svg" alt="" width="36" height="38" /> Sieve
          </Link>
          <nav aria-label="Primary" className="order-last grid w-full grid-cols-5 sm:gap-1 xl:order-none xl:flex xl:w-auto">
            {navigation.map(({ to, label, icon: Icon }) => (
              <NavLink key={to} to={to} end={to === '/'}
                className={({ isActive }) => cn(
                  'group flex min-h-11 flex-col items-center justify-center gap-1 rounded-xl py-2 text-[0.625rem] font-semibold transition active:scale-95 min-[370px]:text-xs sm:flex-row sm:gap-2 sm:rounded-full sm:text-sm xl:px-3',
                  isActive ? 'bg-electric-lime text-dark-ink' : 'text-muted hover:bg-ink/10 hover:text-ink',
                )}>
                <Icon className="size-[17px] transition-transform motion-safe:group-hover:-translate-y-0.5" aria-hidden />{label}
              </NavLink>
            ))}
          </nav>
          <div className="flex items-center gap-1">
            <Connection />
            <ThemeToggle />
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
