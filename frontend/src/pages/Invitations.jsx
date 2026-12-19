import { useState } from 'react'
import { Link } from 'react-router-dom'
import { invitations } from '../api/endpoints'
import { useToast } from '../components/Toast'
import { Button, EmptyState, ErrorBox, PageHeader, Spinner, StatusTag, formatDate } from '../components/ui'
import { useAsync, useDocumentTitle } from '../hooks'

export default function Invitations() {
  useDocumentTitle('Invitations')
  const toast = useToast()
  const [box, setBox] = useState('inbox')
  const [busyId, setBusyId] = useState('')
  const { data, error, loading, reload } = useAsync(() => invitations.list(box), [box])

  async function act(id, fn, message) {
    setBusyId(id)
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
      <PageHeader title="Invitations">Invitations you received, and requests you sent. Pending ones expire after a few days.</PageHeader>
      <div role="tablist" aria-label="Invitation boxes" className="flex gap-2 mb-5">
        {[['inbox', 'Received'], ['sent', 'Sent']].map(([key, label]) => (
          <button key={key} role="tab" aria-selected={box === key} onClick={() => setBox(key)} className={`chip ${box === key ? 'chip-on' : ''}`}>{label}</button>
        ))}
      </div>

      {loading && !data && <Spinner />}
      {error && <ErrorBox message={error} onRetry={reload} />}
      {data && data.length === 0 && (
        <EmptyState title={box === 'inbox' ? 'Nothing received yet' : 'You have not sent any requests'}>
          {box === 'inbox' ? 'When a team invites you, or someone asks to join your team, it shows up here.' : 'Find teammates and send an invitation to start.'}
        </EmptyState>
      )}

      <ul className="space-y-3">
        {data?.map((i) => {
          const pending = i.status === 'pending'
          return (
            <li key={i.id} className="card p-4">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <p className="font-medium">
                    {box === 'inbox'
                      ? <><Link to={`/students/${i.sender_id}`}>{i.sender_name}</Link> {i.kind === 'invite' ? 'invited you to join' : 'asked to join'} </>
                      : <>{i.kind === 'invite' ? 'You invited' : 'You asked to join, via'} <Link to={`/students/${i.receiver_id}`}>{i.receiver_name}</Link> for </>}
                    <Link to={`/teams/${i.team_id}`}>{i.team_name}</Link>
                  </p>
                  <p className="text-sm text-ink-soft">{i.event_name}{i.role ? `. Role: ${i.role}` : ''}. Sent {formatDate(i.created_at)}.{pending ? ` Expires ${formatDate(i.expires_at)}.` : ''}</p>
                </div>
                <StatusTag status={i.status} />
              </div>
              <blockquote className="mt-2 border-l-4 border-brand-200 pl-3 text-sm italic">{i.message}</blockquote>
              {pending && (
                <div className="flex flex-wrap gap-2 mt-3">
                  {box === 'inbox' ? (
                    <>
                      <Button size="sm" loading={busyId === i.id} onClick={() => act(i.id, () => invitations.respond(i.id, true), 'Accepted. The team has a new member.')}>Accept</Button>
                      <Button size="sm" variant="secondary" disabled={busyId === i.id} onClick={() => act(i.id, () => invitations.respond(i.id, false), 'Declined.')}>Decline</Button>
                    </>
                  ) : (
                    <Button size="sm" variant="secondary" loading={busyId === i.id} onClick={() => act(i.id, () => invitations.withdraw(i.id), 'Request withdrawn.')}>Withdraw</Button>
                  )}
                </div>
              )}
            </li>
          )
        })}
      </ul>
    </div>
  )
}
