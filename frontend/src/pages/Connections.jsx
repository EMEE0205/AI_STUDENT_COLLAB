import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { connections } from '../api/endpoints'
import { useAuth } from '../auth/AuthContext'
import { useToast } from '../components/Toast'
import { Button, EmptyState, ErrorBox, PageHeader, Spinner, formatDate } from '../components/ui'
import { useAsync, useDocumentTitle } from '../hooks'

const TABS = [['connected', 'Connected'], ['received', 'Received'], ['sent', 'Sent']]

export default function Connections() {
  useDocumentTitle('Connections')
  const { profile } = useAuth()
  const toast = useToast()
  const [tab, setTab] = useState('connected')
  const [busyId, setBusyId] = useState('')
  const { data, error, loading, reload } = useAsync(() => connections.list(), [])

  const visible = useMemo(() => (data || []).filter((row) => {
    if (tab === 'connected') return row.status === 'accepted'
    if (tab === 'received') return row.status === 'pending' && String(row.addressee_id) === String(profile.id)
    return row.status === 'pending' && String(row.requester_id) === String(profile.id)
  }), [data, profile.id, tab])

  async function act(row, fn, message) {
    setBusyId(row.id)
    try {
      await fn()
      toast.success(message)
      await reload()
    } catch (err) {
      toast.error(err.message)
      await reload()
    } finally {
      setBusyId('')
    }
  }

  return (
    <div className="max-w-3xl">
      <PageHeader title="Connections">Build your network with students you want to work with.</PageHeader>
      <div role="tablist" aria-label="Connection lists" className="flex gap-2 mb-5">
        {TABS.map(([key, label]) => (
          <button key={key} role="tab" aria-selected={tab === key} onClick={() => setTab(key)}
                  className={`chip ${tab === key ? 'chip-on' : ''}`}>{label}</button>
        ))}
      </div>

      {loading && !data && <Spinner />}
      {error && <ErrorBox message={error} onRetry={reload} />}
      {data && visible.length === 0 && (
        <EmptyState title={tab === 'connected' ? 'No connections yet' : tab === 'received' ? 'No requests received' : 'No requests sent'}>
          Connect with a student from their profile, Browse, or your recommended teammates.
        </EmptyState>
      )}
      <ul className="space-y-3">
        {visible.map((row) => {
          const received = tab === 'received'
          const pending = row.status === 'pending'
          return (
            <li key={row.id} className="card p-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <p className="font-medium"><Link to={`/students/${row.other_id}`}>{row.other_name}</Link></p>
                  <p className="text-sm text-ink-soft">{row.other_college}. {pending ? 'Requested' : 'Connected'} {formatDate(row.created_at)}.</p>
                  {row.message && <blockquote className="mt-2 border-l-4 border-brand-200 pl-3 text-sm italic">{row.message}</blockquote>}
                </div>
                {row.status === 'accepted' ? (
                  <div className="flex flex-wrap gap-2">
                    <Link className="btn-primary btn-sm" to="/messages">Message</Link>
                    <Button size="sm" variant="secondary" loading={busyId === row.id}
                            onClick={() => act(row, () => connections.disconnect(row.id), 'Connection removed. Chat is now read-only.')}>Disconnect</Button>
                  </div>
                ) : pending && (
                  <div className="flex flex-wrap gap-2">
                    {received ? (
                      <>
                        <Button size="sm" loading={busyId === row.id}
                                onClick={() => act(row, () => connections.respond(row.id, true), `Connected with ${row.other_name}.`)}>Accept</Button>
                        <Button size="sm" variant="secondary" loading={busyId === row.id}
                                onClick={() => act(row, () => connections.respond(row.id, false), 'Request declined.')}>Decline</Button>
                      </>
                    ) : (
                      <Button size="sm" variant="secondary" loading={busyId === row.id}
                              onClick={() => act(row, () => connections.withdraw(row.id), 'Request withdrawn.')}>Withdraw</Button>
                    )}
                  </div>
                )}
              </div>
            </li>
          )
        })}
      </ul>
    </div>
  )
}
