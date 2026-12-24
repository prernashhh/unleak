import { cn } from '@/lib/utils'

interface GuardianMascotProps {
  className?: string
  online?: boolean
}

export function GuardianMascot({ className, online = true }: GuardianMascotProps) {
  return (
    <svg
      viewBox="0 0 140 140"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={cn('h-28 w-28 shrink-0', className)}
      role="img"
      aria-label="Sieve robotic guardian mascot"
    >
      {/* Antenna mast & beacon */}
      <line x1="70" y1="14" x2="70" y2="30" stroke="#242B24" strokeWidth="3.5" strokeLinecap="round" />
      <circle
        cx="70"
        cy="12"
        r="6"
        fill={online ? '#C8F54A' : '#FF794A'}
        stroke="#242B24"
        strokeWidth="3"
      />

      {/* Side ear sensors */}
      <rect x="16" y="54" width="12" height="28" rx="6" fill="#B9D9FF" stroke="#242B24" strokeWidth="3.5" />
      <rect x="112" y="54" width="12" height="28" rx="6" fill="#B9D9FF" stroke="#242B24" strokeWidth="3.5" />

      {/* Head chassis */}
      <rect x="26" y="30" width="88" height="70" rx="22" fill="#FFFFFF" stroke="#242B24" strokeWidth="3.5" />

      {/* Instrument visor */}
      <rect x="38" y="46" width="64" height="32" rx="12" fill="#242B24" />

      {/* Electric-lime guardian eyes */}
      <circle cx="55" cy="62" r="7.5" fill="#C8F54A" />
      <circle cx="85" cy="62" r="7.5" fill="#C8F54A" />
      <circle cx="57" cy="59.5" r="2" fill="#FFFFFF" />
      <circle cx="87" cy="59.5" r="2" fill="#FFFFFF" />

      {/* Friendly status grille */}
      <line x1="56" y1="88" x2="84" y2="88" stroke="#242B24" strokeWidth="3" strokeLinecap="round" />

      {/* Collar & shield badge */}
      <rect x="44" y="102" width="52" height="22" rx="10" fill="#F6F7ED" stroke="#242B24" strokeWidth="3.5" />
      <circle cx="70" cy="113" r="4.5" fill="#C8F54A" stroke="#242B24" strokeWidth="2.5" />
    </svg>
  )
}
