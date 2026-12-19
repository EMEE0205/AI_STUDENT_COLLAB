// "Squad" characters: original flat 2D role illustrations drawn as SVG (not ACE's artwork).
// One figure per role, different skin tones and hair, no role tied to a gender.
// They are decorative: the role name is always written next to them.

export const ROLE_STYLE = {
  'ML/AI': { key: 'ml', bg: '#E0F2FE', shirt: '#0369A1', skin: '#F1C9A5', hair: '#2B1B17', hairStyle: 'short' },
  Frontend: { key: 'frontend', bg: '#DDEEFF', shirt: '#1D6FD1', skin: '#C98B5B', hair: '#1F1F2E', hairStyle: 'bun' },
  Backend: { key: 'backend', bg: '#FFF1D6', shirt: '#B45309', skin: '#8A5A3B', hair: '#1A1210', hairStyle: 'curly' },
  'UI/UX': { key: 'uiux', bg: '#FFE0EC', shirt: '#BE185D', skin: '#F4D3B5', hair: '#6B3A1F', hairStyle: 'long' },
  Presenter: { key: 'presenter', bg: '#FFE4D1', shirt: '#C2410C', skin: '#A86B3C', hair: '#2B1B17', hairStyle: 'short' },
  Researcher: { key: 'researcher', bg: '#D9F5E8', shirt: '#0F766E', skin: '#E3B48A', hair: '#3B2A20', hairStyle: 'long' },
}

const FALLBACK = { key: 'other', bg: '#E0F2FE', shirt: '#075985', skin: '#E3B48A', hair: '#2B1B17', hairStyle: 'short' }
export const roleStyle = (name) => ROLE_STYLE[name] || FALLBACK

function Hair({ style, color }) {
  switch (style) {
    case 'bun':
      return (
        <g fill={color}>
          <path d="M46 46c0-11 6-17 14-17s14 6 14 17c-4-6-9-8-14-8s-10 2-14 8z" />
          <circle cx="60" cy="27" r="7" />
        </g>
      )
    case 'curly':
      return (
        <g fill={color}>
          {[[47, 40], [54, 34], [62, 33], [70, 36], [74, 44], [46, 47]].map(([x, y]) => (
            <circle key={`${x}-${y}`} cx={x} cy={y} r="7" />
          ))}
        </g>
      )
    case 'long':
      return (
        <g fill={color}>
          <path d="M45 50c-2-16 5-24 15-24s17 8 15 24l1 16c-4 0-6-3-6-8V44c-4-4-9-5-10-5s-6 1-10 5v14c0 5-2 8-6 8z" />
        </g>
      )
    default:
      return <path d="M46 47c-1-13 5-20 14-20s15 7 14 20c-3-6-8-9-14-9s-11 3-14 9z" fill={color} />
  }
}

function Prop({ role }) {
  switch (role) {
    case 'ML/AI': // laptop with a rising chart
      return (
        <g>
          <rect x="38" y="84" width="44" height="22" rx="3" fill="#0C3553" />
          <polyline points="43,101 52,94 59,98 68,89 77,92" fill="none" stroke="#7DD3FC" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" />
          <rect x="32" y="106" width="56" height="5" rx="2.5" fill="#075985" />
        </g>
      )
    case 'Frontend': // monitor showing </>
      return (
        <g>
          <rect x="36" y="82" width="48" height="26" rx="3" fill="#0F2A5C" />
          <text x="60" y="100" textAnchor="middle" fontSize="13" fontFamily="monospace" fontWeight="700" fill="#9CC8FF">{'</>'}</text>
          <rect x="54" y="108" width="12" height="4" fill="#0F2A5C" />
        </g>
      )
    case 'Backend': // server rack
      return (
        <g>
          <rect x="82" y="66" width="26" height="46" rx="4" fill="#3B2A1A" />
          {[72, 84, 96].map((y) => (
            <g key={y}>
              <rect x="86" y={y} width="18" height="8" rx="2" fill="#6B4A2B" />
              <circle cx="90" cy={y + 4} r="1.6" fill="#7BE0A0" />
              <circle cx="95" cy={y + 4} r="1.6" fill="#FFD27A" />
            </g>
          ))}
        </g>
      )
    case 'UI/UX': // tablet with colour swatches and a pen
      return (
        <g>
          <rect x="34" y="82" width="48" height="28" rx="4" fill="#4A1030" transform="rotate(-6 58 96)" />
          <g transform="rotate(-6 58 96)">
            <circle cx="46" cy="92" r="4" fill="#FF8FB8" />
            <circle cx="58" cy="92" r="4" fill="#FFD27A" />
            <circle cx="70" cy="92" r="4" fill="#8FD8FF" />
            <rect x="42" y="100" width="32" height="3" rx="1.5" fill="#FFC2DA" />
          </g>
          <rect x="82" y="78" width="4" height="26" rx="2" fill="#BE185D" transform="rotate(18 84 91)" />
        </g>
      )
    case 'Presenter': // podium with microphone
      return (
        <g>
          <path d="M34 112 L40 86 H80 L86 112 Z" fill="#7C2D12" />
          <rect x="38" y="82" width="44" height="6" rx="3" fill="#9A3A16" />
          <rect x="59" y="68" width="2.5" height="16" fill="#3B1D0E" />
          <circle cx="60" cy="66" r="3.6" fill="#3B1D0E" />
        </g>
      )
    case 'Researcher': // open book and magnifying glass
      return (
        <g>
          <path d="M32 92h26v18H32z M62 92h26v18H62z" fill="#FFFFFF" stroke="#0F766E" strokeWidth="2" />
          <path d="M37 98h16 M37 103h16 M67 98h16 M67 103h16" stroke="#7BC9B4" strokeWidth="2" strokeLinecap="round" />
          <circle cx="94" cy="80" r="8" fill="#D9F5E8" stroke="#0F766E" strokeWidth="3" />
          <path d="M100 86l8 8" stroke="#0F766E" strokeWidth="4" strokeLinecap="round" />
        </g>
      )
    default:
      return null
  }
}

// a different start delay per role, so the characters do not all move in step
const DELAY = { 'ML/AI': 0, Frontend: 0.5, Backend: 1.0, 'UI/UX': 0.3, Presenter: 0.8, Researcher: 0.2 }

/** A role character on its pastel panel. Moves a little (CSS only); see src/index.css. */
export function RoleAvatar({ role, size = 64, panel = true, className = '' }) {
  const s = roleStyle(role)
  const delay = `${DELAY[role] ?? 0}s`
  return (
    <svg viewBox="0 0 120 120" width={size} height={size} aria-hidden="true" focusable="false"
         className={`shrink-0 ${className}`} style={{ '--squad-delay': delay }}>
      {panel && <rect width="120" height="120" rx="22" fill={s.bg} />}
      <g className="squad-figure">
        {/* body */}
        <path d="M34 120c0-28 12-40 26-40s26 12 26 40z" fill={s.shirt} />
        {/* neck and head */}
        <rect x="54" y="64" width="12" height="12" rx="4" fill={s.skin} />
        <circle cx="60" cy="50" r="15" fill={s.skin} />
        <Hair style={s.hairStyle} color={s.hair} />
        {/* face */}
        <g className="squad-eyes" fill="#1B1233">
          <circle cx="55" cy="51" r="1.7" />
          <circle cx="65" cy="51" r="1.7" />
        </g>
        <path d="M55 58c2.5 2.6 7.5 2.6 10 0" fill="none" stroke="#1B1233" strokeWidth="1.8" strokeLinecap="round" />
        <Prop role={role} />
      </g>
    </svg>
  )
}

/** Shown while teammates are being found: the whole squad hops while we search. */
export function SearchingSquad({ label = 'Finding teammates' }) {
  const roles = Object.keys(ROLE_STYLE)
  return (
    <div role="status" className="searching flex flex-col items-center gap-3 py-8">
      <div className="flex gap-2" aria-hidden="true">
        {roles.map((r) => <RoleAvatar key={r} role={r} size={44} />)}
      </div>
      <p className="text-ink-soft">{label}…</p>
    </div>
  )
}

/** An empty seat: shows which role the team still needs. */
export function EmptySeat({ role, size = 56 }) {
  const s = roleStyle(role)
  return (
    <svg viewBox="0 0 120 120" width={size} height={size} aria-hidden="true" focusable="false" className="shrink-0">
      <rect className="seat-pulse" x="3" y="3" width="114" height="114" rx="22" fill="none" stroke={s.shirt} strokeWidth="4" strokeDasharray="9 9" opacity="0.7" />
      <circle cx="60" cy="48" r="15" fill="none" stroke={s.shirt} strokeWidth="4" opacity="0.5" />
      <path d="M36 100c0-18 10-28 24-28s24 10 24 28" fill="none" stroke={s.shirt} strokeWidth="4" strokeLinecap="round" opacity="0.5" />
    </svg>
  )
}
