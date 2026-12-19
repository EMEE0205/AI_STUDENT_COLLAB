import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { ExternalLink, LogOut, Plus, Trash2, UserPlus } from 'lucide-react'
import { teams } from '../api/endpoints'
import { useAuth } from '../auth/AuthContext'
import { useCatalog } from '../components/CatalogContext'
import { RoleAvatar } from '../components/Characters'
import Celebration from '../components/Celebration'
import TeamSeats from '../components/TeamSeats'
import { useToast } from '../components/Toast'
import { Button, ButtonLink, EmptyState, ErrorBox, Field, Modal, PageHeader, Spinner, StatusTag, timeAgo } from '../components/ui'
import { useAsync, useDocumentTitle } from '../hooks'
import WorkspaceCollaboration from './WorkspaceCollaboration'

const TABS = [['overview', 'Overview'], ['tasks', 'Tasks'], ['links', 'Links'], ['checklists', 'Checklists'], ['notes', 'Notes'], ['chat', 'Team chat'], ['activity', 'Activity']]
const SKILL_STATUS = {
  covered: ['tag-ok', 'Covered'],
  weak: ['tag-warn', 'Needs a stronger level'],
  missing: ['tag-bad', 'Nobody yet'],
}

function GapPanel({ gaps }) {
  return (
    <section className="card p-5" aria-labelledby="gap-title">
      <h2 id="gap-title" className="!text-lg mb-1">Skill gaps</h2>
      <p className="text-sm font-medium mb-3">{gaps.summary}</p>
      {gaps.roles.length === 0 ? (
        <p className="text-sm text-ink-soft">Add the roles you still need and we will show which skills are covered.</p>
      ) : (
        <ul className="space-y-3">
          {gaps.roles.map((r) => (
            <li key={r.role}>
              <p className="flex items-center gap-2 font-medium text-sm">
                <RoleAvatar role={r.role} size={28} />{r.role}
                <span className={r.filled ? 'tag-ok' : 'tag-warn'}>{r.filled ? 'Seat filled' : 'Seat open'}</span>
              </p>
              <ul className="mt-1.5 grid gap-1">
                {r.skills.map((s) => {
                  const [cls, text] = SKILL_STATUS[s.status]
                  return (
                    <li key={s.skill} className="flex flex-wrap items-center justify-between gap-2 text-sm">
                      <span>{s.skill}{s.held_by.length ? ` (${s.held_by.join(', ')})` : ''}</span>
                      <span className={cls}>{text}</span>
                    </li>
                  )
                })}
              </ul>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

function Overview({ detail, isLead, onChanged }) {
  const toast = useToast()
  const navigate = useNavigate()
  const { roles } = useCatalog()
  const { team, members, needed_roles: needed } = detail
  const [editing, setEditing] = useState(false)
  const [picked, setPicked] = useState(needed.map((r) => r.id))
  const [busy, setBusy] = useState('')
  const [confirmLeave, setConfirmLeave] = useState(false)

  async function run(kind, fn, okMessage) {
    setBusy(kind)
    try {
      await fn()
      if (okMessage) toast.success(okMessage)
      await onChanged()
    } catch (err) {
      toast.error(err.message)
    } finally {
      setBusy('')
    }
  }
  const saveRoles = () => run('roles', async () => { await teams.setNeededRoles(team.id, picked); setEditing(false) }, 'Needed roles updated.')
  const openSlot = () => run('slot', () => teams.openSlot(team.id), 'One more seat opened.')
  async function leave() {
    setBusy('leave')
    try {
      await teams.leave(team.id)
      toast.success('You left the team.')
      navigate('/teams')
    } catch (err) {
      toast.error(err.message)
      setBusy('')
    }
  }

  return (
    <div className="grid lg:grid-cols-5 gap-6 items-start">
      {team.status === 'full' && (
        <div className="lg:col-span-5">
          <Celebration>
            <p className="font-semibold text-brand-900">Your team is full. Time to start building!</p>
            <p className="text-sm text-ink-soft">Set up your tasks and share your WhatsApp, Drive and GitHub links.</p>
          </Celebration>
        </div>
      )}
      <div className="lg:col-span-3 space-y-5">
        <section className="card p-5">
          <h2 className="!text-lg mb-3">Members</h2>
          <ul className="divide-y divide-brand-100">
            {members.map((m) => (
              <li key={m.student_id} className="py-3 flex gap-3 items-start">
                <RoleAvatar role={m.role} size={48} />
                <div className="min-w-0">
                  <p className="font-medium">
                    <Link to={`/students/${m.student_id}`}>{m.name}</Link>{' '}
                    {m.is_lead && <span className="tag-info">Team lead</span>}
                  </p>
                  <p className="text-sm text-ink-soft">{m.role || 'No role chosen'}. {m.college}. Active {timeAgo(m.last_active_at)}.</p>
                  <p className="text-sm break-words">
                    {m.contact.email}{m.contact.phone ? `. ${m.contact.phone}` : ''}
                  </p>
                </div>
              </li>
            ))}
          </ul>
          <p className="text-xs text-ink-soft mt-2">Teammates can see each other&apos;s contact details. Nobody else can.</p>
        </section>

        <section className="card p-5">
          <h2 className="!text-lg mb-3">Seats</h2>
          <TeamSeats members={members} neededRoles={needed} maxSize={team.max_size} />
          <div className="flex flex-wrap gap-2 mt-4">
            <ButtonLink to={`/finder`} size="sm"><UserPlus size={18} aria-hidden="true" />Find teammates</ButtonLink>
            {isLead && <Button variant="secondary" size="sm" onClick={() => setEditing((e) => !e)}>{editing ? 'Cancel' : 'Edit needed roles'}</Button>}
            {isLead && team.max_size < 10 && <Button variant="secondary" size="sm" loading={busy === 'slot'} onClick={openSlot}><Plus size={18} aria-hidden="true" />Open one more seat</Button>}
          </div>
          {editing && (
            <div className="mt-4 rounded-xl bg-brand-50 p-3">
              <p className="text-sm font-medium mb-2">Roles the team still needs</p>
              <div className="flex flex-wrap gap-2">
                {roles.map((r) => {
                  const on = picked.includes(r.id)
                  return <button type="button" key={r.id} aria-pressed={on} className={`chip ${on ? 'chip-on' : ''}`} onClick={() => setPicked((ids) => (on ? ids.filter((i) => i !== r.id) : [...ids, r.id]))}>{r.name}</button>
                })}
              </div>
              <Button size="sm" className="mt-3" loading={busy === 'roles'} onClick={saveRoles}>Save roles</Button>
            </div>
          )}
        </section>

        <Button variant="danger" onClick={() => setConfirmLeave(true)}><LogOut size={18} aria-hidden="true" />Leave team</Button>
      </div>

      <div className="lg:col-span-2"><GapPanel gaps={detail.skill_gap} /></div>

      {confirmLeave && (
        <Modal title="Leave this team?" onClose={() => setConfirmLeave(false)}
               footer={<><Button variant="secondary" onClick={() => setConfirmLeave(false)}>Stay</Button><Button variant="danger" onClick={leave} loading={busy === 'leave'}>Leave team</Button></>}>
          <p>Your seat opens again{isLead ? ', and the longest-standing member becomes the team lead' : ''}. Other members are told you left.</p>
        </Modal>
      )}
    </div>
  )
}

function Tasks({ detail, onChanged }) {
  const toast = useToast()
  const [title, setTitle] = useState('')
  const [owner, setOwner] = useState('')
  const [busy, setBusy] = useState(false)
  const teamId = detail.team.id

  async function act(fn) {
    try {
      await fn()
      await onChanged()
    } catch (err) {
      toast.error(err.message)
    }
  }
  async function add(e) {
    e.preventDefault()
    if (!title.trim()) return
    setBusy(true)
    await act(() => teams.addTask(teamId, { title: title.trim(), owner_id: owner || null }))
    setTitle('')
    setBusy(false)
  }

  return (
    <div className="max-w-3xl space-y-4">
      <form onSubmit={add} className="card p-4 grid sm:grid-cols-[1fr_12rem_auto] gap-3 items-end">
        <Field label="New task">{(p) => <input {...p} className="input" value={title} maxLength={200} onChange={(e) => setTitle(e.target.value)} placeholder="For example: Draft the pitch" />}</Field>
        <Field label="Owner">
          {(p) => <select {...p} className="input" value={owner} onChange={(e) => setOwner(e.target.value)}>
            <option value="">Nobody yet</option>
            {detail.members.map((m) => <option key={m.student_id} value={m.student_id}>{m.name}</option>)}
          </select>}
        </Field>
        <Button type="submit" loading={busy}><Plus size={18} aria-hidden="true" />Add task</Button>
      </form>

      {detail.tasks.length === 0 ? (
        <EmptyState title="No tasks yet">Break the work into small tasks and give each one an owner.</EmptyState>
      ) : (
        <ul className="space-y-2">
          {detail.tasks.map((t) => (
            <li key={t.id} className="card p-3 flex flex-wrap items-center gap-3">
              <div className="flex-1 min-w-[12rem]">
                <p className={`font-medium ${t.status === 'done' ? 'line-through text-ink-soft' : ''}`}>{t.title}</p>
                <p className="text-sm text-ink-soft">{t.owner_name ? `Owner: ${t.owner_name}` : 'No owner yet'}</p>
              </div>
              <StatusTag status={t.status} />
              <label className="sr-only" htmlFor={`status-${t.id}`}>Status of {t.title}</label>
              <select id={`status-${t.id}`} className="input !w-auto" value={t.status} onChange={(e) => act(() => teams.updateTask(teamId, t.id, { status: e.target.value }))}>
                <option value="todo">To do</option>
                <option value="in_progress">In progress</option>
                <option value="done">Done</option>
              </select>
              <label className="sr-only" htmlFor={`owner-${t.id}`}>Owner of {t.title}</label>
              <select id={`owner-${t.id}`} className="input !w-auto" value={t.owner_id || ''}
                      onChange={(e) => act(() => teams.updateTask(teamId, t.id, e.target.value ? { owner_id: e.target.value } : { clear_owner: true }))}>
                <option value="">Nobody</option>
                {detail.members.map((m) => <option key={m.student_id} value={m.student_id}>{m.name}</option>)}
              </select>
              <button className="btn-ghost !px-3" aria-label={`Delete task ${t.title}`} onClick={() => act(() => teams.deleteTask(teamId, t.id))}>
                <Trash2 size={18} aria-hidden="true" />
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

function Links({ detail, onChanged }) {
  const toast = useToast()
  const [label, setLabel] = useState('')
  const [url, setUrl] = useState('')
  const [busy, setBusy] = useState(false)
  const teamId = detail.team.id

  async function add(e) {
    e.preventDefault()
    setBusy(true)
    try {
      await teams.addLink(teamId, { label: label.trim(), url: url.trim() })
      setLabel('')
      setUrl('')
      await onChanged()
    } catch (err) {
      toast.error(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="max-w-3xl space-y-4">
      <p className="text-ink-soft">TeamUp chat is available in the Team chat tab. Keep using the tools you already like for files and link them here.</p>
      <form onSubmit={add} className="card p-4 grid sm:grid-cols-[10rem_1fr_auto] gap-3 items-end">
        <Field label="Name">{(p) => <input {...p} className="input" required list="link-names" value={label} maxLength={60} onChange={(e) => setLabel(e.target.value)} placeholder="WhatsApp" />}</Field>
        <datalist id="link-names"><option value="WhatsApp group" /><option value="Google Drive folder" /><option value="GitHub repository" /><option value="Figma file" /></datalist>
        <Field label="Link">{(p) => <input {...p} className="input" type="url" required value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://" />}</Field>
        <Button type="submit" loading={busy}><Plus size={18} aria-hidden="true" />Add link</Button>
      </form>
      {detail.links.length === 0 ? (
        <EmptyState title="No links yet">Add your WhatsApp group, Drive folder or GitHub repository so everyone finds them in one place.</EmptyState>
      ) : (
        <ul className="space-y-2">
          {detail.links.map((l) => (
            <li key={l.id} className="card p-3 flex items-center gap-3">
              <a className="flex-1 min-w-0 font-medium break-words inline-flex items-center gap-2" href={l.url} target="_blank" rel="noopener noreferrer">
                {l.label}<ExternalLink size={16} aria-hidden="true" /><span className="sr-only">(opens in a new tab)</span>
              </a>
              <button className="btn-ghost !px-3" aria-label={`Remove link ${l.label}`}
                      onClick={async () => { try { await teams.deleteLink(teamId, l.id); await onChanged() } catch (err) { toast.error(err.message) } }}>
                <Trash2 size={18} aria-hidden="true" />
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

export default function Workspace() {
  const { id } = useParams()
  const { profile } = useAuth()
  const [tab, setTab] = useState('overview')
  const { data, error, loading, reload } = useAsync(() => teams.get(id), [id])
  useDocumentTitle(data?.team.name || 'Team')

  if (loading && !data) return <Spinner />
  if (error && !data) return <ErrorBox message={error === 'Team not found' ? 'We could not find this team, or you are not a member of it.' : error} />
  if (!data) return null

  const isLead = data.members.some((m) => m.student_id === profile.id && m.is_lead)
  return (
    <div>
      <PageHeader title={data.team.name}>
        {data.team.event_name}. {data.team.goal || 'No goal written yet.'}
      </PageHeader>
      <div role="tablist" aria-label="Team sections" className="flex gap-2 mb-6">
        {TABS.map(([key, label]) => (
          <button key={key} role="tab" aria-selected={tab === key} onClick={() => setTab(key)} className={`chip ${tab === key ? 'chip-on' : ''}`}>{label}</button>
        ))}
      </div>
      {tab === 'overview' && <Overview detail={data} isLead={isLead} onChanged={reload} />}
      {tab === 'tasks' && <Tasks detail={data} onChanged={reload} />}
      {tab === 'links' && <Links detail={data} onChanged={reload} />}
      {['checklists', 'notes', 'chat', 'activity'].includes(tab) && <WorkspaceCollaboration tab={tab} teamId={data.team.id} detail={data} isLead={isLead} />}
    </div>
  )
}
