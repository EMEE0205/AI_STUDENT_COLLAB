import { Link } from 'react-router-dom'
import { Plus } from 'lucide-react'
import { teams } from '../api/endpoints'
import TeamSeats from '../components/TeamSeats'
import { ButtonLink, EmptyState, ErrorBox, PageHeader, Spinner } from '../components/ui'
import { useAsync, useDocumentTitle } from '../hooks'

export default function MyTeams() {
  useDocumentTitle('My teams')
  const { data, error, loading, reload } = useAsync(async () => {
    const mine = await teams.mine()
    return Promise.all(mine.map((t) => teams.get(t.team.id)))
  }, [])

  return (
    <div>
      <PageHeader title="My teams" actions={<ButtonLink to="/teams/new" variant="secondary" size="sm"><Plus size={18} aria-hidden="true" />New team</ButtonLink>}>
        Every team you lead or belong to, with the seats still open.
      </PageHeader>
      {loading && <Spinner />}
      {error && <ErrorBox message={error} onRetry={reload} />}
      {data && data.length === 0 && (
        <EmptyState title="No teams yet" action={<ButtonLink to="/finder">Find teammates</ButtonLink>}>
          Look for teammates first, or create a team for an event and invite people to it.
        </EmptyState>
      )}
      <div className="grid gap-4">
        {data?.map((d) => (
          <article key={d.team.id} className="card p-5">
            <div className="flex flex-wrap justify-between gap-2 mb-3">
              <div>
                <h2 className="!text-lg"><Link to={`/teams/${d.team.id}`} className="no-underline text-brand-900 hover:underline">{d.team.name}</Link></h2>
                <p className="text-sm text-ink-soft">{d.team.event_name}</p>
              </div>
              <span className={d.team.status === 'full' ? 'tag-ok' : 'tag-warn'}>{d.team.slots_filled} of {d.team.max_size} seats filled</span>
            </div>
            <TeamSeats members={d.members} neededRoles={d.needed_roles} maxSize={d.team.max_size} />
            <div className="flex flex-wrap items-center justify-between gap-2 mt-3">
              <p className="text-sm font-medium">{d.skill_gap.summary}</p>
              <ButtonLink to={`/teams/${d.team.id}`} variant="secondary" size="sm">Open team page</ButtonLink>
            </div>
          </article>
        ))}
      </div>
    </div>
  )
}
