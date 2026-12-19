import { Link } from 'react-router-dom'
import { Search, Mail, Users, Bell } from 'lucide-react'
import { invitations, notifications, teams } from '../api/endpoints'
import { useAuth } from '../auth/AuthContext'
import TeamSeats from '../components/TeamSeats'
import { ButtonLink, CompletenessBar, EmptyState, ErrorBox, Spinner, StatusTag, formatDate } from '../components/ui'
import { useAsync, useDocumentTitle } from '../hooks'

async function loadDashboard() {
  const [inbox, mine, notes] = await Promise.all([
    invitations.list('inbox', 'pending'),
    teams.mine(),
    notifications.list({ unread_only: true, limit: 1 }),
  ])
  const details = await Promise.all(mine.slice(0, 3).map((t) => teams.get(t.team.id)))
  return { inbox, details, unread: notes.unread_count }
}

export default function Dashboard() {
  useDocumentTitle('Home')
  const { profile } = useAuth()
  const { data, error, loading, reload } = useAsync(loadDashboard, [])
  const firstName = profile?.name?.split(' ')[0] ?? ''
  const completeness = profile?.completeness

  return (
    <div className="space-y-6">
      <section className="rounded-3xl bg-brand-800 text-white p-6 sm:p-8 relative overflow-hidden">
        <div className="absolute -right-10 -top-10 h-48 w-48 rounded-full bg-brand-600/60" aria-hidden="true" />
        <div className="absolute right-16 -bottom-14 h-36 w-36 rounded-full bg-brand-500/40" aria-hidden="true" />
        <div className="relative max-w-xl">
          <h1 className="!text-white">Hi {firstName}, who is on your team?</h1>
          <p className="mt-2 text-brand-100">
            Pick an event, say which roles you still need, and see teammates who fill the gaps, with the reason for each.
          </p>
          <div className="mt-5 flex flex-wrap gap-3">
            <ButtonLink to="/finder" variant="secondary" className="!bg-white">
              <Search size={20} aria-hidden="true" /> Find teammates
            </ButtonLink>
          </div>
        </div>
      </section>

      {completeness && completeness.percent < 100 && (
        <section className="card p-5">
          <CompletenessBar percent={completeness.percent} />
          <p className="text-sm text-ink-soft mt-2">
            Still to add: {completeness.missing.join(', ')}. A fuller profile gives you better matches.{' '}
            <Link to="/profile">Update your profile</Link>
          </p>
        </section>
      )}

      {loading && <Spinner />}
      {error && <ErrorBox message={error} onRetry={reload} />}

      {data && (
        <div className="grid lg:grid-cols-5 gap-6">
          <section className="lg:col-span-3 space-y-4" aria-labelledby="my-teams">
            <h2 id="my-teams" className="flex items-center gap-2"><Users size={22} aria-hidden="true" />My teams</h2>
            {data.details.length === 0 ? (
              <EmptyState title="You are not in a team yet"
                          action={<ButtonLink to="/finder">Find teammates</ButtonLink>}>
                Start from an event: tell us the roles you need and we will suggest people.
              </EmptyState>
            ) : (
              data.details.map((d) => (
                <article key={d.team.id} className="card p-5">
                  <div className="flex flex-wrap justify-between gap-2 mb-3">
                    <div>
                      <h3><Link to={`/teams/${d.team.id}`} className="no-underline text-brand-900 hover:underline">{d.team.name}</Link></h3>
                      <p className="text-sm text-ink-soft">{d.team.event_name}</p>
                    </div>
                    <span className={d.team.status === 'full' ? 'tag-ok' : 'tag-warn'}>
                      {d.team.slots_filled} of {d.team.max_size} seats filled
                    </span>
                  </div>
                  <TeamSeats members={d.members} neededRoles={d.needed_roles} maxSize={d.team.max_size} />
                  <p className="text-sm mt-3 font-medium">{d.skill_gap.summary}</p>
                </article>
              ))
            )}
          </section>

          <div className="lg:col-span-2 space-y-4">
            <section className="card p-5" aria-labelledby="my-invites">
              <h2 id="my-invites" className="flex items-center gap-2 mb-3"><Mail size={22} aria-hidden="true" />Invitations</h2>
              {data.inbox.length === 0 ? (
                <p className="text-ink-soft">Nothing is waiting for your reply.</p>
              ) : (
                <ul className="space-y-3">
                  {data.inbox.slice(0, 3).map((i) => (
                    <li key={i.id} className="text-sm">
                      <p><span className="font-medium">{i.sender_name}</span> {i.kind === 'invite' ? 'invited you to' : 'asked to join'} <span className="font-medium">{i.team_name}</span></p>
                      <p className="text-ink-soft">Expires {formatDate(i.expires_at)}</p>
                    </li>
                  ))}
                </ul>
              )}
              <ButtonLink to="/invitations" variant="secondary" size="sm" className="mt-3">
                {data.inbox.length ? `Reply to ${data.inbox.length} request${data.inbox.length === 1 ? '' : 's'}` : 'Open invitations'}
              </ButtonLink>
            </section>

            <section className="card p-5" aria-labelledby="my-notes">
              <h2 id="my-notes" className="flex items-center gap-2 mb-2"><Bell size={22} aria-hidden="true" />Updates</h2>
              <p className="text-ink-soft">{data.unread ? `${data.unread} unread update${data.unread === 1 ? '' : 's'}.` : 'You are all caught up.'}</p>
              <ButtonLink to="/notifications" variant="secondary" size="sm" className="mt-3">See updates</ButtonLink>
            </section>
          </div>
        </div>
      )}
    </div>
  )
}
