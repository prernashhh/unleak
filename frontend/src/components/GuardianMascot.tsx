import { useId } from 'react'

export function GuardianMascot() {
  const grid = useId()
  return (
    <svg viewBox="0 0 500 340" role="img" aria-label="Unleak’s smiling guardian waving from a radar dial"
      className="guardian w-full" fill="none" strokeLinecap="round" strokeLinejoin="round">
      <defs>
        <pattern id={grid} width="28" height="28" patternUnits="userSpaceOnUse">
          <path d="M0 28V0H28" stroke="#b9d9ff" opacity=".25" />
        </pattern>
      </defs>
      {/* Reticle and etched scale */}
      <g transform="translate(250 170)" stroke="#a7cbb4">
        <circle r="159" fill={`url(#${grid})`} strokeDasharray="2 7" opacity=".65" />
        <circle r="135" strokeOpacity=".45" />
        <circle r="110" fill="#345445" strokeOpacity=".5" />
        <path d="M-222 0h113M109 0h113M0-169v52M0 112v56" opacity=".6" />
        {Array.from({ length: 60 }, (_, i) => (
          <path key={i} transform={`rotate(${i * 6})`} d={i % 5 ? 'M0-139v-3' : 'M0-139v-9'}
            strokeWidth={i % 5 ? 1 : 2} opacity={i % 5 ? .45 : .9} />
        ))}
        <ellipse rx="202" ry="62" transform="rotate(-19)" stroke="#B9D9FF" opacity=".8" />
        <circle cx="-177" cy="79" r="6" fill="#B9D9FF" stroke="none" />
        <path d="M-170-89v16m-8-8h16m305 186v14m-7-7h14M-103 100v8m-4-4h8" strokeWidth="2" />
      </g>
      <path fill="#C8F54A" d="M391 49q2 16 17 18-15 2-17 18-2-16-17-18 15-2 17-18M112 109q1 10 11 11-10 1-11 11-1-10-11-11 10-1 11-11" />
      <ellipse cx="244" cy="296" rx="54" ry="6" fill="#122c23" />
      <g stroke="#142b22" strokeWidth="4" fill="white">
        {/* Suspended chassis, joint and waving glove */}
        <g transform="rotate(5 245 215)">
          <rect x="218" y="246" width="54" height="21" rx="10" fill="#B9D9FF" />
          <path d="M231 259h28" strokeWidth="3" />
          <path d="M193 207q-29 3-32 38c0 18 19 19 25 3l13-24z" fill="#B9D9FF" />
          <path d="M171 218q-12 15-8 28" stroke="white" strokeWidth="6" />
          <path d="M283 218q48 13 61-29" fill="none" strokeWidth="25" />
          <path d="M283 218q48 13 61-29" fill="none" stroke="#B9D9FF" strokeWidth="16" />
          <g className="glove">
            <path d="M329 192q-13-7-12-22l2-14q1-10 11-6l-2-17c-1-12 13-12 15-2l3 16 6-19c4-10 17-5 14 5l-5 19 10-10c8-7 17 2 11 10l-15 26q-13 23-38 14Z" />
            <path d="M331 150l5 12q15 1 15 12" fill="none" strokeWidth="3" />
            <path d="M347 110l1-10m16 15 8-11m10 22 12-5" stroke="#C8F54A" strokeWidth="3" />
          </g>
          <path d="M190 189h108l-8 44q-5 22-35 22h-25q-31 0-36-25z" fill="#B9D9FF" />
          <path d="M191 190h94l-7 36q-5 17-23 17h-39q-16 0-20-13z" stroke="none" />
          <path d="M229 208l14-5 14 5v9q0 12-14 18-14-6-14-18Z" fill="#C8F54A" strokeWidth="3" />
          <path d="M237 217l4 4 8-9" fill="none" strokeWidth="3" />
        </g>
        <g transform="rotate(-8 238 137)">
          <path d="M243 87V53" />
          <circle cx="243" cy="48" r="11" fill="#C8F54A" />
          <path d="M179 57h-31q-15 0-15 16v18" stroke="#B9D9FF" strokeWidth="2" fill="none" />
          <rect x="135" y="113" width="203" height="53" rx="18" fill="#B9D9FF" />
          <rect x="146" y="76" width="180" height="124" rx="51" fill="#B9D9FF" />
          <rect x="146" y="72" width="170" height="119" rx="49" />
          <rect x="158" y="88" width="144" height="86" rx="38" fill="#192f29" />
          <path d="M173 117q6-15 25-17h25" stroke="#537266" strokeWidth="5" fill="none" />
          <g className="guardian-eyes" fill="#C8F54A" stroke="none">
            <rect x="193" y="114" width="18" height="32" rx="9" />
            <rect x="248" y="114" width="18" height="32" rx="9" />
          </g>
          <path d="M220 145q9 11 19 0" fill="none" stroke="#C8F54A" strokeWidth="4" />
          <path d="M182 145h6m83 0h6" stroke="#B9D9FF" />
          <path d="M219 182h22" strokeWidth="3" />
        </g>
      </g>
    </svg>
  )
}
