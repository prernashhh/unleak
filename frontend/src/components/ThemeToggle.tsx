import { Moon, Sun } from 'lucide-react'
import { useEffect, useState } from 'react'

import { Button } from '@/components/ui/button'

const preference = 'unleak.theme'

type Theme = 'light' | 'dark'

function initialTheme(): Theme {
  // index.html has already applied a saved choice. Without one, follow the system.
  const applied = document.documentElement.dataset.theme
  if (applied === 'light' || applied === 'dark') return applied
  return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
}

export function ThemeToggle() {
  const [theme, setTheme] = useState<Theme>(initialTheme)
  const next: Theme = theme === 'dark' ? 'light' : 'dark'
  const label = `Switch to ${next} theme`
  const Icon = theme === 'dark' ? Sun : Moon

  // Until the user chooses, the page follows the operating theme, so the toggle does too.
  useEffect(() => {
    const query = window.matchMedia('(prefers-color-scheme: dark)')
    const follow = () => {
      if (!document.documentElement.dataset.theme) setTheme(query.matches ? 'dark' : 'light')
    }
    query.addEventListener('change', follow)
    return () => query.removeEventListener('change', follow)
  }, [])

  function change() {
    const root = document.documentElement
    root.classList.add('theme-transition')
    window.setTimeout(() => root.classList.remove('theme-transition'), 250)
    root.dataset.theme = next
    setTheme(next)
    try {
      localStorage.setItem(preference, next)
    } catch {
      // The choice still applies until reload when storage is unavailable.
    }
  }

  return (
    <Button variant="ghost" className="size-11 shrink-0 p-0" onClick={change} aria-label={label} title={label}>
      <Icon key={theme} className="swap-in size-[18px]" aria-hidden />
    </Button>
  )
}
