import { RoleAvatar, EmptySeat } from './Characters'

/**
 * The signature view of TeamUp: a row of seats around the team's table.
 * Filled seats show a teammate and their role; dashed seats show the roles the team still needs.
 */
export default function TeamSeats({ members = [], neededRoles = [], maxSize, size = 56 }) {
  const open = Math.max((maxSize ?? members.length + neededRoles.length) - members.length, 0)
  const roleSeats = neededRoles.slice(0, open)
  const plainSeats = Math.max(open - roleSeats.length, 0)
  return (
    <ul className="flex flex-wrap gap-x-4 gap-y-3" aria-label="Team seats">
      {members.map((m) => (
        <li key={m.student_id} className="flex flex-col items-center w-20 text-center">
          <RoleAvatar role={m.role} size={size} />
          <span className="text-sm font-medium leading-tight mt-1 line-clamp-1 max-w-full">{m.name.split(' ')[0]}</span>
          <span className="text-xs text-ink-soft">{m.role || 'Member'}{m.is_lead ? ' (lead)' : ''}</span>
        </li>
      ))}
      {roleSeats.map((r) => (
        <li key={r.id ?? r.name} className="flex flex-col items-center w-20 text-center">
          <EmptySeat role={r.name} size={size} />
          <span className="text-sm font-medium leading-tight mt-1">{r.name}</span>
          <span className="text-xs text-amber-900">Needed</span>
        </li>
      ))}
      {Array.from({ length: plainSeats }).map((_, i) => (
        <li key={`open-${i}`} className="flex flex-col items-center w-20 text-center">
          <EmptySeat role="" size={size} />
          <span className="text-sm leading-tight mt-1 text-ink-soft">Open seat</span>
        </li>
      ))}
    </ul>
  )
}
