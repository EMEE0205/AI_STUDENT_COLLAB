import { useState } from 'react'
import { Link } from 'react-router-dom'
import { notifications } from '../api/endpoints'
import { useToast } from '../components/Toast'
import { Button, EmptyState, ErrorBox, PageHeader, Spinner, timeAgo } from '../components/ui'
import { useAsync, useDocumentTitle } from '../hooks'

const SETTINGS = [
  ['invites', 'Invitations and connection requests', 'When someone invites you, asks to join your team, sends a connection request, or replies.'],
  ['team_updates', 'Team updates', 'When a member joins or leaves, or your team is full.'],
  ['deadlines', 'Event deadlines', 'When an event you joined is about to close.'],
]

export default function Notifications() {
  useDocumentTitle('Updates')
  const toast = useToast()
  const list = useAsync(() => notifications.list({ limit: 50 }), [])
  const settings = useAsync(() => notifications.settings(), [])
  const [saving, setSaving] = useState(false)

  async function toggle(key) {
    const next = { ...settings.data, [key]: !settings.data[key] }
    setSaving(true)
    try {
      await notifications.saveSettings(next)
      await settings.reload()
      toast.success('Update settings saved.')
    } catch (err) {
      toast.error(err.message)
    } finally {
      setSaving(false)
    }
  }

  async function readAll() {
    try {
      await notifications.readAll()
      await list.reload()
    } catch (err) {
      toast.error(err.message)
    }
  }

  return (
    <div className="max-w-3xl space-y-8">
      <PageHeader title="Updates" actions={list.data?.unread_count > 0 && <Button variant="secondary" size="sm" onClick={readAll}>Mark all as read</Button>}>
        Only the updates you choose below. Nothing else.
      </PageHeader>

      {list.loading && !list.data && <Spinner />}
      {list.error && <ErrorBox message={list.error} onRetry={list.reload} />}
      {list.data && list.data.notifications.length === 0 && <EmptyState title="You are all caught up">New invitations and team updates appear here.</EmptyState>}
      <ul className="space-y-2">
        {list.data?.notifications.map((n) => (
          <li key={n.id} className={`card p-3 flex items-start gap-3 ${n.is_read ? '' : '!border-brand-400'}`}>
            <span className={n.is_read ? 'tag-neutral' : 'tag-info'}>{n.is_read ? 'Read' : 'New'}</span>
            <div className="flex-1">
              {n.data?.route && n.data.route.startsWith('/') && !n.data.route.startsWith('//')
                ? <Link to={n.data.route} className="font-medium">{n.message}</Link>
                : <p>{n.message}</p>}
              <p className="text-sm text-ink-soft">{timeAgo(n.created_at)}</p>
            </div>
          </li>
        ))}
      </ul>

      <section className="card p-5" aria-labelledby="settings-title">
        <h2 id="settings-title" className="!text-lg mb-3">What should we tell you about?</h2>
        {settings.data && (
          <ul className="space-y-3">
            {SETTINGS.map(([key, label, hint]) => (
              <li key={key}>
                <label className="flex items-start gap-3 cursor-pointer min-h-[44px]">
                  <input type="checkbox" className="mt-1 h-5 w-5 shrink-0 accent-brand-600" checked={settings.data[key]} disabled={saving} onChange={() => toggle(key)} />
                  <span><span className="block font-medium">{label}</span><span className="block text-sm text-ink-soft">{hint}</span></span>
                </label>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  )
}
