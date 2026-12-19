import { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { events, teams } from '../api/endpoints'
import { useCatalog } from '../components/CatalogContext'
import { RoleAvatar } from '../components/Characters'
import { Button, ButtonLink, ErrorBox, PageHeader, SampleTag, Spinner, formatDate } from '../components/ui'
import { useAsync, useDocumentTitle } from '../hooks'

export const PRIORITIES = [
  ['balanced', 'Balanced', 'A mix of skills, role, availability, interests and experience.'],
  ['skill_gaps_first', 'Fill my skill gaps first', 'Put people who cover what your team is missing at the top.'],
  ['best_skill_match', 'Best skill match', 'Put the strongest skills for the role at the top.'],
  ['weekend_availability', 'Same weekend availability', 'Only show people who are free on weekends, and rank time higher.'],
]

export default function Finder() {
  useDocumentTitle('Team Finder')
  const navigate = useNavigate()
  const { roles } = useCatalog()
  const { data, error, loading, reload } = useAsync(async () => {
    const [list, mine] = await Promise.all([events.list(), teams.mine()])
    return { list, mine }
  }, [])

  const [eventId, setEventId] = useState(null)
  const [roleIds, setRoleIds] = useState([])
  const [priority, setPriority] = useState('balanced')
  const [formError, setFormError] = useState('')

  const myTeam = useMemo(
    () => data?.mine.find((t) => t.team.event_id === eventId) ?? null,
    [data, eventId],
  )

  // pre-select the roles the team still needs
  useEffect(() => {
    if (!myTeam) return
    teams.gaps(myTeam.team.id).then((gaps) => {
      const ids = roles.filter((r) => gaps.missing_roles.includes(r.name)).map((r) => r.id)
      if (ids.length) setRoleIds(ids)
    }).catch(() => {})
  }, [myTeam, roles])

  const toggleRole = (id) => setRoleIds((ids) => (ids.includes(id) ? ids.filter((r) => r !== id) : [...ids, id]))

  function submit(e) {
    e.preventDefault()
    if (!eventId) return setFormError('Choose an event first.')
    if (!roleIds.length) return setFormError('Pick at least one role your team needs.')
    setFormError('')
    const params = new URLSearchParams({ event: eventId, roles: roleIds.join(','), priority })
    if (myTeam) params.set('team', myTeam.team.id)
    navigate(`/recommended?${params}`)
  }

  if (loading) return <Spinner />
  if (error) return <ErrorBox message={error} onRetry={reload} />

  return (
    <form onSubmit={submit} className="max-w-3xl space-y-8">
      <PageHeader title="Team Finder">Choose an event, tell us who your team still needs, and we suggest teammates.</PageHeader>

      <fieldset>
        <legend className="mb-3"><h2>1. Which event?</h2></legend>
        <div className="grid gap-3">
          {data.list.map((ev) => {
            const mine = data.mine.find((t) => t.team.event_id === ev.id)
            const on = eventId === ev.id
            return (
              <label key={ev.id} className={`card p-4 cursor-pointer flex gap-3 items-start ${on ? '!border-brand-500 ring-2 ring-brand-300' : ''}`}>
                <input type="radio" name="event" className="mt-1.5 h-5 w-5 shrink-0 accent-brand-600" checked={on} onChange={() => setEventId(ev.id)} />
                <span className="flex-1">
                  <span className="flex flex-wrap items-center gap-2">
                    <span className="font-semibold text-brand-900">{ev.name.replace(' (sample event)', '')}</span>
                    {ev.sample_data_label && <SampleTag label="Sample event" />}
                  </span>
                  <span className="block text-sm text-ink-soft">{ev.theme}. {formatDate(ev.start_date)}. Teams of {ev.team_size_min} to {ev.team_size_max}. Register by {formatDate(ev.registration_deadline)}.</span>
                  {mine && <span className="block text-sm mt-1 text-brand-800">Your team: {mine.team.name}. {mine.skill_gap_summary}</span>}
                </span>
              </label>
            )
          })}
        </div>
      </fieldset>

      <fieldset>
        <legend className="mb-1"><h2>2. Who does your team still need?</h2></legend>
        <p className="text-ink-soft mb-3">{myTeam ? 'We selected the roles your team is missing. Change them if you like.' : 'Pick one or more roles.'}</p>
        <div className="flex flex-wrap gap-2">
          {roles.map((r) => {
            const on = roleIds.includes(r.id)
            return (
              <button type="button" key={r.id} aria-pressed={on} onClick={() => toggleRole(r.id)} className={`chip !pl-1.5 ${on ? 'chip-on' : ''}`}>
                <RoleAvatar role={r.name} size={34} panel={!on} />{r.name}
              </button>
            )
          })}
        </div>
      </fieldset>

      <fieldset>
        <legend className="mb-3"><h2>3. What matters most? <span className="text-base font-normal text-ink-soft">(optional)</span></h2></legend>
        <div className="grid gap-2">
          {PRIORITIES.map(([value, label, hint]) => (
            <label key={value} className={`flex gap-3 items-start rounded-xl border p-3 cursor-pointer min-h-[44px] bg-white ${priority === value ? 'border-brand-500 bg-brand-50' : 'border-brand-100'}`}>
              <input type="radio" name="priority" className="mt-1 h-5 w-5 shrink-0 accent-brand-600" checked={priority === value} onChange={() => setPriority(value)} />
              <span><span className="block font-medium">{label}</span><span className="block text-sm text-ink-soft">{hint}</span></span>
            </label>
          ))}
        </div>
      </fieldset>

      {formError && <p role="alert" className="text-red-700">{formError}</p>}
      <div className="flex flex-wrap gap-3 items-center">
        <Button type="submit">Find matches</Button>
        <ButtonLink to="/browse" variant="ghost">Browse all students</ButtonLink>
      </div>
      {eventId && !myTeam && (
        <p className="text-sm text-ink-soft">
          You do not have a team for this event yet. You can look at matches now and{' '}
          <Link to={`/teams/new?event=${eventId}&roles=${roleIds.join(',')}`}>create your team</Link> when you are ready to invite someone.
        </p>
      )}
    </form>
  )
}
