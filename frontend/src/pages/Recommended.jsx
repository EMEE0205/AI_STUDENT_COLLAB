import { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { Ban, CircleCheck, Flag, MoreVertical, TriangleAlert, UserPlus } from 'lucide-react'
import { invitations, matching, safety, teams } from '../api/endpoints'
import { useCatalog } from '../components/CatalogContext'
import { RoleAvatar, SearchingSquad } from '../components/Characters'
import ConnectionAction from '../components/ConnectionAction'
import TeamSeats from '../components/TeamSeats'
import { useToast } from '../components/Toast'
import {
  Button, ButtonLink, EmptyState, ErrorBox, Field, Modal, PageHeader, SampleTag, ScoreRing, Spinner, VerifiedTag,
} from '../components/ui'
import { useDocumentTitle } from '../hooks'
import { PRIORITIES } from './Finder'

const REPORT_REASONS = [
  ['spam', 'Spam'], ['fake_profile', 'Fake profile'], ['harassment', 'Harassment'],
  ['inappropriate', 'Inappropriate content'], ['other', 'Something else'],
]

/** Table showing exactly how the score was calculated: score x weight = points. */
export function Breakdown({ breakdown, total }) {
  const rows = Object.values(breakdown)
  return (
    <details className="mt-3 group">
      <summary className="cursor-pointer min-h-[44px] flex items-center text-sm font-medium text-brand-700">
        How this score was calculated
      </summary>
      <div className="overflow-x-auto">
        <table className="w-full text-sm mt-1">
          <thead>
            <tr className="text-left text-ink-soft">
              <th className="py-1 pr-2 font-medium">Factor</th>
              <th className="py-1 px-2 font-medium text-right">Score</th>
              <th className="py-1 px-2 font-medium text-right">Weight</th>
              <th className="py-1 pl-2 font-medium text-right">Points</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.label} className="border-t border-brand-100">
                <td className="py-1 pr-2">{r.label}</td>
                <td className="py-1 px-2 text-right">{Math.round(r.score * 100)}%</td>
                <td className="py-1 px-2 text-right">{Math.round(r.weight * 100)}%</td>
                <td className="py-1 pl-2 text-right">{(r.contribution * 100).toFixed(1)}</td>
              </tr>
            ))}
            <tr className="border-t-2 border-brand-200 font-semibold">
              <td className="py-1 pr-2" colSpan={3}>Compatibility score</td>
              <td className="py-1 pl-2 text-right">{total}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p className="text-xs text-ink-soft mt-2">
        Skill levels are self-declared. The weights are proposed design choices and may change as we learn from real use.
      </p>
    </details>
  )
}

function InviteModal({ candidate, team, event, roles, onClose, onSent }) {
  const toast = useToast()
  const [message, setMessage] = useState(
    `Hi ${candidate.name.split(' ')[0]}, our team needs a ${candidate.assigned_role} for ${event.name.replace(' (sample event)', '')}. Would you like to join us?`,
  )
  const [roleId, setRoleId] = useState(candidate.assigned_role_id)
  const [busy, setBusy] = useState(false)

  async function send() {
    setBusy(true)
    try {
      await invitations.send({ kind: 'invite', team_id: team.id, receiver_id: candidate.student_id, role_id: Number(roleId), message: message.trim() })
      toast.success(`Invitation sent to ${candidate.name}.`)
      onSent(candidate.student_id)
      onClose()
    } catch (err) {
      toast.error(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal title={`Invite ${candidate.name}`} onClose={onClose}
           footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button>
                    <Button onClick={send} loading={busy} disabled={!message.trim()}>Send invitation</Button></>}>
      <div className="space-y-4">
        <Field label="Role you are inviting them for">
          {(p) => <select {...p} className="input" value={roleId} onChange={(e) => setRoleId(e.target.value)}>
            {roles.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
          </select>}
        </Field>
        <Field label="Your message" hint={`${message.length} of 500 characters. Say why you are inviting them.`}>
          {(p) => <textarea {...p} className="input" rows={4} maxLength={500} value={message} onChange={(e) => setMessage(e.target.value)} />}
        </Field>
        <p className="text-sm text-ink-soft">They see your name and message. Contact details are shared only if they accept.</p>
      </div>
    </Modal>
  )
}

function ReportModal({ candidate, onClose }) {
  const toast = useToast()
  const [reason, setReason] = useState('spam')
  const [details, setDetails] = useState('')
  const [busy, setBusy] = useState(false)
  async function send() {
    setBusy(true)
    try {
      await safety.report({ student_id: candidate.student_id, reason, details: details.trim() || null })
      toast.success('Thank you. We recorded your report.')
      onClose()
    } catch (err) {
      toast.error(err.message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <Modal title={`Report ${candidate.name}`} onClose={onClose}
           footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button onClick={send} loading={busy}>Send report</Button></>}>
      <div className="space-y-4">
        <Field label="What is the problem?">
          {(p) => <select {...p} className="input" value={reason} onChange={(e) => setReason(e.target.value)}>
            {REPORT_REASONS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </select>}
        </Field>
        <Field label="Details (optional)">
          {(p) => <textarea {...p} className="input" rows={3} maxLength={500} value={details} onChange={(e) => setDetails(e.target.value)} />}
        </Field>
      </div>
    </Modal>
  )
}

function BlockModal({ candidate, onClose, onBlocked }) {
  const toast = useToast()
  const [busy, setBusy] = useState(false)
  async function block() {
    setBusy(true)
    try {
      await safety.block(candidate.student_id)
      toast.success(`${candidate.name} is blocked. You will not see each other in results.`)
      onBlocked(candidate.student_id)
      onClose()
    } catch (err) {
      toast.error(err.message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <Modal title={`Block ${candidate.name}?`} onClose={onClose}
           footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button variant="danger" onClick={block} loading={busy}>Block student</Button></>}>
      <p>You will not appear in each other&apos;s results, and any pending invitations between you are withdrawn.</p>
    </Modal>
  )
}

function CandidateCard({ c, canInvite, onInvite, onReport, onBlock }) {
  const [menu, setMenu] = useState(false)
  return (
    <article className="card p-4 sm:p-5" aria-label={`${c.name}, ${c.assigned_role}`}>
      <div className="flex gap-4">
        <RoleAvatar role={c.assigned_role} size={72} className="hidden sm:block" />
        <div className="flex-1 min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="!text-lg"><Link to={`/students/${c.student_id}`} className="no-underline text-brand-900 hover:underline">{c.name}</Link></h3>
            {c.verified && <VerifiedTag />}
            {c.sample_data_label && <SampleTag />}
          </div>
          <p className="text-sm text-ink-soft">{c.assigned_role}. {c.college}</p>
        </div>
        <div className="flex items-start gap-1">
          <ScoreRing value={c.match_score} />
          <div className="relative">
            <button className="btn-ghost !px-2" aria-label={`More options for ${c.name}`} aria-expanded={menu} onClick={() => setMenu((m) => !m)}>
              <MoreVertical size={20} aria-hidden="true" />
            </button>
            {menu && (
              <div className="absolute right-0 z-10 mt-1 w-44 card p-1">
                <button className="w-full text-left btn-ghost !justify-start" onClick={() => { setMenu(false); onReport(c) }}><Flag size={18} aria-hidden="true" />Report</button>
                <button className="w-full text-left btn-ghost !justify-start !text-red-700" onClick={() => { setMenu(false); onBlock(c) }}><Ban size={18} aria-hidden="true" />Block</button>
              </div>
            )}
          </div>
        </div>
      </div>

      <div className="mt-3 space-y-1.5">
        <p className="text-sm font-semibold">Why recommended</p>
        <ul className="space-y-1">
          {c.reasons.map((r) => (
            <li key={r} className="flex gap-2 text-sm"><CircleCheck size={18} className="text-green-700 shrink-0 mt-0.5" aria-hidden="true" /><span>{r}</span></li>
          ))}
        </ul>
        {c.cautions.length > 0 && (
          <>
            <p className="text-sm font-semibold pt-1">Things to know</p>
            <ul className="space-y-1">
              {c.cautions.map((r) => (
                <li key={r} className="flex gap-2 text-sm text-amber-900"><TriangleAlert size={18} className="shrink-0 mt-0.5" aria-hidden="true" /><span>{r}</span></li>
              ))}
            </ul>
          </>
        )}
      </div>

      <Breakdown breakdown={c.breakdown} total={c.match_score} />

      <div className="mt-3 flex flex-wrap gap-2">
        <ButtonLink to={`/students/${c.student_id}`} variant="secondary" size="sm">View profile</ButtonLink>
        <ConnectionAction studentId={c.student_id} name={c.name} status={c.connection_status} connectionId={c.connection_id} />
        {c.already_invited ? (
          <span className="tag-warn self-center">Invitation sent</span>
        ) : (
          <Button size="sm" onClick={() => onInvite(c)}><UserPlus size={18} aria-hidden="true" />{canInvite ? 'Send invite' : 'Create team to invite'}</Button>
        )}
      </div>
    </article>
  )
}

function NotFound({ info, backTo }) {
  return (
    <section className="card p-5 sm:p-6 space-y-5" aria-labelledby="nf-title">
      <h2 id="nf-title">No matches found</h2>
      <div>
        <h3>What we searched</h3>
        <ul className="list-disc pl-5 text-sm mt-1">
          <li>Event: {info.searched.event}</li>
          <li>Roles: {info.searched.roles.join(', ')}</li>
          <li>Availability: {info.searched.availability}</li>
        </ul>
      </div>
      <div>
        <h3>Why nothing matched</h3>
        <ul className="list-disc pl-5 text-sm mt-1">{info.reasons.map((r) => <li key={r}>{r}</li>)}</ul>
      </div>
      <div>
        <h3>What could work instead</h3>
        <ul className="space-y-2 mt-1 text-sm">
          {info.alternatives.map((a) => (
            <li key={a.idea}>
              <span className="font-medium">{a.idea}.</span> {a.detail}
              {a.examples?.length > 0 && (
                <ul className="list-disc pl-5 mt-1">
                  {a.examples.map((e) => (
                    <li key={e.student_id}><Link to={`/students/${e.student_id}`}>{e.name}</Link> ({e.role}, {e.college}). Free on {e.available.join(' and ') || 'other days'}, {e.hours_per_week} h/week.</li>
                  ))}
                </ul>
              )}
            </li>
          ))}
        </ul>
      </div>
      <div>
        <h3>Next steps</h3>
        <ul className="list-disc pl-5 text-sm mt-1">{info.next_steps.map((s) => <li key={s}>{s}</li>)}</ul>
        <div className="flex flex-wrap gap-2 mt-3">
          <ButtonLink to={backTo} variant="secondary">Change my search</ButtonLink>
          <ButtonLink to="/browse" variant="ghost">Browse all students</ButtonLink>
        </div>
      </div>
    </section>
  )
}

export default function Recommended() {
  useDocumentTitle('Recommended teammates')
  const [params] = useSearchParams()
  const { roles } = useCatalog()
  const navigate = useNavigate()

  const eventId = Number(params.get('event'))
  const roleIds = useMemo(() => (params.get('roles') || '').split(',').filter(Boolean).map(Number), [params])
  const priority = params.get('priority') || 'balanced'
  const teamId = params.get('team')

  const [state, setState] = useState({ loading: true, error: null, result: null, team: null })
  const [tab, setTab] = useState('all')
  const [invite, setInvite] = useState(null)
  const [report, setReport] = useState(null)
  const [block, setBlock] = useState(null)
  const [reloadKey, setReloadKey] = useState(0)

  useEffect(() => {
    if (!eventId || !roleIds.length) {
      setState({ loading: false, error: 'Choose an event and roles in the Team Finder first.', result: null, team: null })
      return
    }
    let cancelled = false
    setState((s) => ({ ...s, loading: true, error: null }))
    ;(async () => {
      try {
        const body = { event_id: eventId, needed_role_ids: roleIds, priority, limit: 20 }
        if (teamId) body.team_id = teamId
        const [result, team] = await Promise.all([matching.run(body), teamId ? teams.get(teamId) : Promise.resolve(null)])
        if (!cancelled) setState({ loading: false, error: null, result, team })
      } catch (err) {
        if (!cancelled) setState({ loading: false, error: err.message, result: null, team: null })
      }
    })()
    return () => { cancelled = true }
  }, [eventId, roleIds, priority, teamId, reloadKey])

  const { result, team } = state
  const markInvited = (id) => setState((s) => ({ ...s, result: { ...s.result, results: s.result.results.map((c) => (c.student_id === id ? { ...c, already_invited: true } : c)) } }))
  const removeCandidate = (id) => setState((s) => ({ ...s, result: { ...s.result, results: s.result.results.filter((c) => c.student_id !== id) } }))

  const backTo = `/finder`
  const createTeamUrl = `/teams/new?event=${eventId}&roles=${roleIds.join(',')}&next=${encodeURIComponent(`/recommended?${params}`)}`
  const roleNames = roles.filter((r) => roleIds.includes(r.id)).map((r) => r.name)
  const visible = useMemo(() => {
    if (!result) return []
    return tab === 'all' ? result.results : result.results.filter((c) => c.assigned_role === tab)
  }, [result, tab])
  const priorityLabel = PRIORITIES.find(([v]) => v === priority)?.[1]

  function startInvite(c) {
    if (!team) return navigate(createTeamUrl)   // invitations are sent from a team: create one first
    setInvite(c)
  }

  return (
    <div>
      <PageHeader title="Recommended teammates"
                  actions={<ButtonLink to={backTo} variant="secondary" size="sm">Change search</ButtonLink>}>
        {result ? `${result.event.name.replace(' (sample event)', '')}. Looking for: ${roleNames.join(', ')}. Priority: ${priorityLabel}.` : 'Finding people for your team.'}
      </PageHeader>

      {state.loading && <SearchingSquad label="Finding teammates" />}
      {state.error && <ErrorBox message={state.error} onRetry={() => setReloadKey((k) => k + 1)} />}

      {result && (
        <div className="grid lg:grid-cols-3 gap-6 items-start">
          <div className="lg:col-span-2 space-y-4">
            {result.results.length > 0 && (
              <div role="tablist" aria-label="Filter by role" className="flex flex-wrap gap-2">
                {[['all', `All (${result.results.length})`], ...result.needed_roles.map((r) => [r.name, `${r.name} (${result.grouped_by_role[r.name]?.length || 0})`])].map(([value, label]) => (
                  <button key={value} role="tab" aria-selected={tab === value} onClick={() => setTab(value)} className={`chip ${tab === value ? 'chip-on' : ''}`}>{label}</button>
                ))}
              </div>
            )}

            {result.not_found ? (
              <NotFound info={result.not_found} backTo={backTo} />
            ) : visible.length === 0 ? (
              <EmptyState title="No one left in this group">Try another role tab or change your search.</EmptyState>
            ) : (
              visible.map((c) => (
                <CandidateCard key={c.student_id} c={c} canInvite={Boolean(team)} onInvite={startInvite} onReport={setReport} onBlock={setBlock} />
              ))
            )}

            <details className="text-sm text-ink-soft">
              <summary className="cursor-pointer min-h-[44px] flex items-center">How we searched</summary>
              <ul className="list-disc pl-5">
                <li>{result.funnel.visible_and_eligible} verified students were visible and free to join a team for this event.</li>
                <li>{result.funnel.after_availability_filter} share your availability.</li>
                <li>{result.funnel.relevant_to_needed_roles} fit at least one role you need.</li>
              </ul>
            </details>
            <p className="text-sm text-ink-soft">{result.disclaimer}</p>
          </div>

          <aside className="space-y-4 lg:sticky lg:top-24" aria-label="Your team">
            <section className="card p-4">
              <h2 className="!text-lg mb-3">Your team</h2>
              {team ? (
                <>
                  <p className="text-sm font-medium mb-2">{team.team.name}</p>
                  <TeamSeats members={team.members} neededRoles={team.needed_roles} maxSize={team.team.max_size} size={48} />
                  <p className="text-sm mt-3 font-medium">{team.skill_gap.summary}</p>
                  <Link to={`/teams/${team.team.id}`} className="text-sm inline-block mt-2">Open team page</Link>
                </>
              ) : (
                <>
                  <p className="text-sm text-ink-soft mb-3">You are searching on your own. Create a team to send invitations.</p>
                  <ButtonLink to={createTeamUrl} size="sm">Create my team</ButtonLink>
                </>
              )}
            </section>
          </aside>
        </div>
      )}

      {invite && team && (
        <InviteModal candidate={invite} team={team.team} event={result.event} roles={roles} onClose={() => setInvite(null)} onSent={markInvited} />
      )}
      {report && <ReportModal candidate={report} onClose={() => setReport(null)} />}
      {block && <BlockModal candidate={block} onClose={() => setBlock(null)} onBlocked={removeCandidate} />}
    </div>
  )
}
