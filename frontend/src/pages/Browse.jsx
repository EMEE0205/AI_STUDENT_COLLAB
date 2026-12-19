import { useState } from 'react'
import { Link } from 'react-router-dom'
import { students } from '../api/endpoints'
import { useCatalog } from '../components/CatalogContext'
import { RoleAvatar } from '../components/Characters'
import ConnectionAction from '../components/ConnectionAction'
import { Button, EmptyState, ErrorBox, Field, PageHeader, SampleTag, Spinner, VerifiedTag } from '../components/ui'
import { useAsync, useDocumentTitle } from '../hooks'

export default function Browse() {
  useDocumentTitle('Browse students')
  const { roles } = useCatalog()
  const [filters, setFilters] = useState({ q: '', role_id: '', college: '' })
  const [applied, setApplied] = useState(filters)
  const { data, error, loading, reload } = useAsync(() => students.browse({ ...applied, limit: 30 }), [applied])

  return (
    <div>
      <PageHeader title="Browse students">Everyone who chose to be listed. Students who hide their profile never appear here.</PageHeader>
      <form className="card p-4 grid sm:grid-cols-[1fr_12rem_1fr_auto] gap-3 items-end mb-5" onSubmit={(e) => { e.preventDefault(); setApplied(filters) }}>
        <Field label="Name">{(p) => <input {...p} className="input" value={filters.q} onChange={(e) => setFilters({ ...filters, q: e.target.value })} />}</Field>
        <Field label="Role">{(p) => <select {...p} className="input" value={filters.role_id} onChange={(e) => setFilters({ ...filters, role_id: e.target.value })}><option value="">Any role</option>{roles.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}</select>}</Field>
        <Field label="College">{(p) => <input {...p} className="input" value={filters.college} onChange={(e) => setFilters({ ...filters, college: e.target.value })} />}</Field>
        <Button type="submit">Search</Button>
      </form>

      {loading && !data && <Spinner />}
      {error && <ErrorBox message={error} onRetry={reload} />}
      {data && data.results.length === 0 && <EmptyState title="No students match">Try fewer filters, or invite friends to create a profile.</EmptyState>}
      <ul className="grid sm:grid-cols-2 gap-3">
        {data?.results.map((s) => {
          const role = s.preferred_roles[0]?.name || s.skills[0]?.role
          return (
            <li key={s.id} className="card p-4 flex gap-3">
              <RoleAvatar role={role} size={56} />
              <div className="min-w-0 flex-1">
                <p className="font-medium"><Link to={`/students/${s.id}`}>{s.name}</Link></p>
                <p className="text-sm text-ink-soft">{s.college}</p>
                <p className="text-sm">{s.skills.slice(0, 3).map((k) => k.skill).join(', ') || 'No skills listed'}</p>
                <div className="flex flex-wrap gap-1.5 mt-1.5">{s.verified && <VerifiedTag />}{s.sample_data_label && <SampleTag />}</div>
                <div className="mt-3"><ConnectionAction studentId={s.id} name={s.name} status={s.connection_status} connectionId={s.connection_id} /></div>
              </div>
            </li>
          )
        })}
      </ul>
    </div>
  )
}
