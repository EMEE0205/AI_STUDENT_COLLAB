import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { Ban, Flag, Lock } from 'lucide-react'
import { events, matching, safety, students } from '../api/endpoints'
import { useAuth } from '../auth/AuthContext'
import { useCatalog } from '../components/CatalogContext'
import { RoleAvatar } from '../components/Characters'
import ConnectionAction from '../components/ConnectionAction'
import { useToast } from '../components/Toast'
import { Button, ErrorBox, Field, LevelTag, Modal, SampleTag, Spinner, VerifiedTag } from '../components/ui'
import { useAsync, useDocumentTitle } from '../hooks'

const REASONS = [['spam', 'Spam'], ['fake_profile', 'Fake profile'], ['harassment', 'Harassment'], ['inappropriate', 'Inappropriate content'], ['other', 'Something else']]

function SkillFit({ other }) {
  const { roles } = useCatalog()
  const { profile } = useAuth()
  const toast = useToast()
  const evs = useAsync(() => events.list(), [])
  const [eventId, setEventId] = useState('')
  const [roleId, setRoleId] = useState('')
  const [report, setReport] = useState(null)
  const [busy, setBusy] = useState(false)

  async function compare(e) {
    e.preventDefault()
    setBusy(true)
    try {
      setReport(await matching.skillMatch({ student_ids: [profile.id, other.id], event_id: Number(eventId), role_ids: [Number(roleId)] }))
    } catch (err) {
      toast.error(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="card p-5" aria-labelledby="fit-title">
      <h2 id="fit-title" className="!text-lg mb-1">How well do our skills fit?</h2>
      <p className="text-sm text-ink-soft mb-3">Compare you and {other.name.split(' ')[0]} on the skills an event needs for one role.</p>
      <form onSubmit={compare} className="grid sm:grid-cols-[1fr_1fr_auto] gap-3 items-end">
        <Field label="Event">{(p) => <select {...p} className="input" required value={eventId} onChange={(e) => setEventId(e.target.value)}><option value="">Choose</option>{evs.data?.map((ev) => <option key={ev.id} value={ev.id}>{ev.name.replace(' (sample event)', '')}</option>)}</select>}</Field>
        <Field label="Role">{(p) => <select {...p} className="input" required value={roleId} onChange={(e) => setRoleId(e.target.value)}><option value="">Choose</option>{roles.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}</select>}</Field>
        <Button type="submit" loading={busy}>Compare</Button>
      </form>
      {report && (
        <div className="mt-4 space-y-3 text-sm">
          <p className="font-medium">Required skills: {report.required_skills.join(', ')}</p>
          <ul className="space-y-2">
            {report.per_student.map((s) => (
              <li key={s.student_id} className="rounded-xl bg-brand-50 p-3">
                <p className="font-semibold">{s.name}: {s.skill_percent}% skill match</p>
                <p className="text-ink-soft break-words">{s.calculation}</p>
              </li>
            ))}
          </ul>
          <div className="rounded-xl bg-brand-50 p-3">
            <p className="font-semibold">Together: {report.group.team_coverage_percent}% of the skills covered</p>
            <p className="text-ink-soft break-words">{report.group.coverage_calculation}</p>
            <p className="mt-1">Overlap {report.group.overlap_percent}%. Complementary {report.group.complementarity_percent}%.</p>
            {report.group.weak_skills.length > 0 && <p className="mt-1">Still weak or missing: {report.group.weak_skills.join(', ')}.</p>}
          </div>
          <p className="text-xs text-ink-soft">{report.caveat}</p>
        </div>
      )}
    </section>
  )
}

export default function StudentProfile() {
  const { id } = useParams()
  const { profile } = useAuth()
  const toast = useToast()
  const navigate = useNavigate()
  const { data, error, loading } = useAsync(() => students.get(id), [id])
  const [modal, setModal] = useState(null)
  const [reason, setReason] = useState('spam')
  const [details, setDetails] = useState('')
  const [busy, setBusy] = useState(false)
  useDocumentTitle(data?.name || 'Student')

  if (loading) return <Spinner />
  if (error) return <ErrorBox message={error === 'Student not found' ? 'We could not find this student.' : error} />
  const isMe = data.id === profile.id
  const primaryRole = data.preferred_roles[0]?.name || data.skills[0]?.role

  async function doReport() {
    setBusy(true)
    try { await safety.report({ student_id: data.id, reason, details: details.trim() || null }); toast.success('Thank you. We recorded your report.'); setModal(null) }
    catch (err) { toast.error(err.message) } finally { setBusy(false) }
  }
  async function doBlock() {
    setBusy(true)
    try { await safety.block(data.id); toast.success(`${data.name} is blocked.`); navigate(-1) }
    catch (err) { toast.error(err.message); setBusy(false) }
  }

  const byRole = data.skills.reduce((acc, s) => ({ ...acc, [s.role]: [...(acc[s.role] || []), s] }), {})

  return (
    <div className="max-w-3xl space-y-5">
      <section className="card p-5 sm:p-6 flex gap-4 items-start">
        <RoleAvatar role={primaryRole} size={88} />
        <div className="flex-1 min-w-0">
          <h1 className="!text-2xl">{data.name}</h1>
          <p className="text-ink-soft">{data.college}</p>
          <div className="flex flex-wrap gap-2 mt-2">
            {data.verified && <VerifiedTag />}
            {data.sample_data_label && <SampleTag />}
            {data.preferred_roles.map((r) => <span key={r.id} className="tag-info">{r.name}</span>)}
          </div>
          {data.bio && <p className="mt-3">{data.bio}</p>}
        </div>
      </section>

      <section className="card p-5 space-y-3" aria-labelledby="skills-title">
        <h2 id="skills-title" className="!text-lg">Skills</h2>
        {Object.keys(byRole).length === 0 && <p className="text-ink-soft">No skills listed yet.</p>}
        {Object.entries(byRole).map(([role, list]) => (
          <div key={role}>
            <p className="text-sm font-medium text-ink-soft mb-1">{role}</p>
            <ul className="flex flex-wrap gap-2">
              {list.map((s) => (
                <li key={s.skill_id} className="flex items-center gap-2 rounded-xl border border-brand-100 px-3 py-1.5 text-sm">
                  <span className="font-medium">{s.skill}</span><LevelTag level={s.level} />
                  {s.proof_link && <a href={s.proof_link} target="_blank" rel="noopener noreferrer">Proof<span className="sr-only"> (opens in a new tab)</span></a>}
                </li>
              ))}
            </ul>
          </div>
        ))}
        <p className="text-xs text-ink-soft">Levels are self-declared by the student.</p>
      </section>

      <section className="card p-5 grid sm:grid-cols-2 gap-4 text-sm" aria-labelledby="about-title">
        <h2 id="about-title" className="!text-lg sm:col-span-2 -mb-2">Availability and experience</h2>
        <p><span className="font-medium">Free on:</span> {[data.availability.weekdays && 'weekdays', data.availability.weekends && 'weekends'].filter(Boolean).join(' and ') || 'not shared'}. About {data.availability.hours_per_week} h/week.</p>
        <p><span className="font-medium">Experience:</span> {data.projects_count} project(s), {data.competitions_count} competition(s).</p>
        <p className="sm:col-span-2"><span className="font-medium">Interests:</span> {data.interests.join(', ') || 'not shared'}</p>
      </section>

      <section className="card p-5" aria-labelledby="contact-title">
        <h2 id="contact-title" className="!text-lg mb-2">Contact</h2>
        {data.contact ? (
          <p className="break-words">{data.contact.email}{data.contact.phone ? `. ${data.contact.phone}` : ''}</p>
        ) : (
          <p className="flex items-start gap-2 text-ink-soft"><Lock size={18} className="mt-0.5 shrink-0" aria-hidden="true" />{data.contact_note}</p>
        )}
      </section>

      {!isMe && <SkillFit other={data} />}

      <div className="flex flex-wrap gap-2">
        {isMe ? <Link className="btn-secondary" to="/profile">Edit my profile</Link> : (
          <>
            <Button variant="secondary" size="sm" onClick={() => setModal('report')}><Flag size={18} aria-hidden="true" />Report</Button>
            <Button variant="danger" size="sm" onClick={() => setModal('block')}><Ban size={18} aria-hidden="true" />Block</Button>
            <ConnectionAction studentId={data.id} name={data.name} status={data.connection_status} connectionId={data.connection_id} />
          </>
        )}
      </div>

      {modal === 'report' && (
        <Modal title={`Report ${data.name}`} onClose={() => setModal(null)} footer={<><Button variant="secondary" onClick={() => setModal(null)}>Cancel</Button><Button onClick={doReport} loading={busy}>Send report</Button></>}>
          <div className="space-y-4">
            <Field label="What is the problem?">{(p) => <select {...p} className="input" value={reason} onChange={(e) => setReason(e.target.value)}>{REASONS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>}</Field>
            <Field label="Details (optional)">{(p) => <textarea {...p} className="input" rows={3} maxLength={500} value={details} onChange={(e) => setDetails(e.target.value)} />}</Field>
          </div>
        </Modal>
      )}
      {modal === 'block' && (
        <Modal title={`Block ${data.name}?`} onClose={() => setModal(null)} footer={<><Button variant="secondary" onClick={() => setModal(null)}>Cancel</Button><Button variant="danger" onClick={doBlock} loading={busy}>Block student</Button></>}>
          <p>You will not appear in each other&apos;s results, and any pending invitations between you are withdrawn.</p>
        </Modal>
      )}
    </div>
  )
}
