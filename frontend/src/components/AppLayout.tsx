import {
  FlaskConical,
  LayoutDashboard,
  ListFilter,
  Menu,
  RefreshCw,
  ShieldCheck,
  SlidersHorizontal,
  X,
} from 'lucide-react'
import { useState } from 'react'
import { NavLink, Outlet } from 'react-router-dom'

import { useHealthQuery } from '@/api/health'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'

const NAV_ITEMS = [
  { to: '/', label: 'Overview', icon: LayoutDashboard, end: true },
  { to: '/requests', label: 'Requests', icon: ListFilter, end: false },
  { to: '/policies', label: 'Policies', icon: SlidersHorizontal, end: false },
  { to: '/playground', label: 'Playground', icon: FlaskConical, end: false },
] as const

export function AppLayout() {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)
  const healthQuery = useHealthQuery()

  const statusBadge = (() => {
    if (healthQuery.isPending) {
      return (
        <Badge variant="ice" aria-live="polite">
          <span className="h-2 w-2 rounded-full bg-dark-ink/50" aria-hidden="true" />
          Checking gateway...
        </Badge>
      )
    }

    if (healthQuery.isError || !healthQuery.data) {
      return (
        <Badge variant="orange" aria-live="polite">
          <span className="h-2 w-2 rounded-full bg-dark-ink" aria-hidden="true" />
          Backend offline
        </Badge>
      )
    }

    return (
      <Badge variant="lime" aria-live="polite">
        <span className="h-2 w-2 rounded-full bg-dark-ink" aria-hidden="true" />
        Online · v{healthQuery.data.version}
      </Badge>
    )
  })()

  return (
    <div className="min-h-screen bg-chalk text-dark-ink">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-50 focus:rounded-md focus:border-2 focus:border-dark-ink focus:bg-electric-lime focus:px-3 focus:py-2 focus:text-sm focus:font-semibold"
      >
        Skip to main content
      </a>

      <header className="sticky top-0 z-30 border-b-2 border-dark-ink bg-white">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-4 py-3 sm:px-6">
          <div className="flex items-center gap-6">
            <NavLink
              to="/"
              className="flex items-center gap-2.5 rounded-md focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-dark-ink"
            >
              <span className="flex h-9 w-9 items-center justify-center rounded-lg border-2 border-dark-ink bg-electric-lime">
                <ShieldCheck className="h-5 w-5 text-dark-ink" aria-hidden="true" />
              </span>
              <span className="flex flex-col leading-none">
                <span className="font-display text-lg font-bold tracking-tight">Sieve</span>
                <span className="text-[11px] font-medium text-dark-ink/70">
                  AI Security Gateway
                </span>
              </span>
            </NavLink>

            <nav aria-label="Primary" className="hidden items-center gap-1 md:flex">
              {NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
                <NavLink
                  key={to}
                  to={to}
                  end={end}
                  className={({ isActive }) =>
                    cn(
                      'inline-flex items-center gap-2 rounded-lg px-3 py-2 text-sm font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-dark-ink',
                      isActive
                        ? 'border-2 border-dark-ink bg-electric-lime text-dark-ink'
                        : 'border-2 border-transparent text-dark-ink/80 hover:bg-chalk hover:text-dark-ink',
                    )
                  }
                >
                  <Icon className="h-4 w-4" aria-hidden="true" />
                  {label}
                </NavLink>
              ))}
            </nav>
          </div>

          <div className="flex items-center gap-2">
            {statusBadge}
            <Button
              variant="ghost"
              size="sm"
              onClick={() => void healthQuery.refetch()}
              aria-label="Refresh backend connection status"
              title="Refresh backend connection status"
              disabled={healthQuery.isFetching}
              className="hidden sm:inline-flex"
            >
              <RefreshCw
                className={cn('h-3.5 w-3.5', healthQuery.isFetching && 'animate-spin')}
                aria-hidden="true"
              />
            </Button>

            <Button
              variant="outline"
              size="sm"
              className="md:hidden"
              onClick={() => setMobileMenuOpen((prev) => !prev)}
              aria-expanded={mobileMenuOpen}
              aria-controls="mobile-nav"
              aria-label={mobileMenuOpen ? 'Close navigation menu' : 'Open navigation menu'}
            >
              {mobileMenuOpen ? (
                <X className="h-4 w-4" aria-hidden="true" />
              ) : (
                <Menu className="h-4 w-4" aria-hidden="true" />
              )}
            </Button>
          </div>
        </div>

        {mobileMenuOpen ? (
          <nav
            id="mobile-nav"
            aria-label="Mobile navigation"
            className="border-t-2 border-dark-ink bg-chalk px-4 py-3 md:hidden"
          >
            <div className="grid grid-cols-2 gap-2">
              {NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
                <NavLink
                  key={to}
                  to={to}
                  end={end}
                  onClick={() => setMobileMenuOpen(false)}
                  className={({ isActive }) =>
                    cn(
                      'inline-flex items-center gap-2 rounded-lg border-2 px-3 py-2 text-sm font-medium focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-dark-ink',
                      isActive
                        ? 'border-dark-ink bg-electric-lime text-dark-ink'
                        : 'border-dark-ink/20 bg-white text-dark-ink',
                    )
                  }
                >
                  <Icon className="h-4 w-4" aria-hidden="true" />
                  {label}
                </NavLink>
              ))}
            </div>
          </nav>
        ) : null}
      </header>

      <main id="main-content" className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
        <Outlet />
      </main>
    </div>
  )
}
