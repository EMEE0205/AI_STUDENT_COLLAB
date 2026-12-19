import { useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { events, teams } from '../api/endpoints'
import { useAuth } from '../auth/AuthContext'
import { useCatalog } from '../components/CatalogContext'
import { RoleAvatar } from '../components/Characters'
import { useToast } from '../components/Toast'
import { Button, ErrorBox, Field, PageHeader, Spinner } from '../components/ui'
import { useAsync, useDocumentTitle } from '../hooks'

export default function TeamNew() {
  useDocumentTitle('Create team')
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const toast = useToast()
  const { profile } = useAuth()
  const { roles } = useCatalog()
  const { data: eventList, error, loading, reload } = useAsync(() => events.list(), [])

  const [eventId, setEventId] = useState(params.get('event') || '')
  const [name, setName] = useState('')
  const [goal, setGoal] = useState('')
  const [maxSize, setMaxSize] = useState(4)
  const [needed, setNeeded] = useState((params.get('roles') || '').split(',').filter(Boolean).map(Number))
  const [myRole, setMyRole] = useState(profile?.preferred_roles?.[0]?.id ?? '')
  const [busy, setBusy] = useState(false)
  const [formError, setFormError] = useState('')

  const toggle = (id) => setNeeded((ids) => (ids.includes(id) ? ids.filter((r) => r !== id) : [...ids, id]))

  async function submit(e) {
    e.preventDefault()
    if (!eventId) return setFormError('Choose an event.')
    if (!name.trim()) return setFormError('Give your team a name.')
    setFormError('')
    setBusy(true)
    try {
      const created = await teams.create({
        event_id: Number(eventId), name: name.trim(), goal: goal.trim() || null, max_size: Number(maxSize),
        needed_role_ids: needed.filter((id) => id !== Number(myRole)), my_role_id: myRole ? Number(myRole) : null,
      })
      toast.success('Team created.')
      const next = params.get('next')
      if (next) {
        // return to the search, now with the new team attached
        const url = new URL(next, window.location.origin)
        url.searchParams.set('team', created.team.id)
        navigate(url.pathname + url.search)
      } else navigate(`/teams/${created.team.id}`)
    } catch (err) {
      setFormError(err.message)
    } finally {
      setBusy(false)
    }
  }

  if (loading) return <Spinner />
  if (error) return <ErrorBox message={error} onRetry={reload} />

  return (
    <form onSubmit={submit} className="max-w-2xl space-y-6">
      <PageHeader title="Create your team">You lead the team and invite people to it. You can have one team per event.</PageHeader>
      <div className="card p-5 space-y-5">
        <Field label="Event">
          {(p) => (
            <select {...p} className="input" value={eventId} onChange={(e) => setEventId(e.target.value)}>
              <option value="">Choose an event</option>
              {eventList.map((ev) => <option key={ev.id} value={ev.id}>{ev.name}</option>)}
            </select>
          )}
        </Field>
        <Field label="Team name">{(p) => <input {...p} className="input" value={name} maxLength={80} onChange={(e) => setName(e.target.value)} />}</Field>
        <Field label="What do you want to build? (optional)">{(p) => <textarea {...p} className="input" rows={2} maxLength={300} value={goal} onChange={(e) => setGoal(e.target.value)} />}</Field>
        <div className="grid sm:grid-cols-2 gap-4">
          <Field label="Team size" hint="Including you.">
            {(p) => <input {...p} className="input" type="number" min="2" max="10" value={maxSize} onChange={(e) => setMaxSize(e.target.value)} />}
          </Field>
          <Field label="Your role in the team">
            {(p) => (
              <select {...p} className="input" value={myRole} onChange={(e) => setMyRole(e.target.value)}>
                <option value="">No specific role</option>
                {roles.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
              </select>
            )}
          </Field>
        </div>
        <fieldset>
          <legend className="field-label">Roles you still need</legend>
          <div className="flex flex-wrap gap-2">
            {roles.filter((r) => r.id !== Number(myRole)).map((r) => {
              const on = needed.includes(r.id)
              return <button type="button" key={r.id} aria-pressed={on} onClick={() => toggle(r.id)} className={`chip !pl-1.5 ${on ? 'chip-on' : ''}`}><RoleAvatar role={r.name} size={34} panel={!on} />{r.name}</button>
            })}
          </div>
        </fieldset>
      </div>
      {formError && <p role="alert" className="text-red-700">{formError}</p>}
      <Button type="submit" loading={busy}>Create team</Button>
    </form>
  )
}
