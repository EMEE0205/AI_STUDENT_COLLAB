import { useEffect, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { MoreVertical, Trash2 } from 'lucide-react'
import { chats, teams } from '../api/endpoints'
import { useAuth } from '../auth/AuthContext'
import { useToast } from '../components/Toast'
import { Button, EmptyState, ErrorBox, Field, Modal, Spinner, timeAgo } from '../components/ui'

const REPORT_REASONS = [['spam', 'Spam'], ['fake_profile', 'Fake profile'], ['harassment', 'Harassment'], ['inappropriate', 'Inappropriate content'], ['other', 'Something else']]

function ChecklistPanel({ teamId, members, isLead }) {
  const { profile } = useAuth()
  const toast = useToast()
  const [lists, setLists] = useState(null)
  const [error, setError] = useState('')
  const [title, setTitle] = useState('')
  const [itemText, setItemText] = useState('')
  const [assignee, setAssignee] = useState('')
  const [dueDate, setDueDate] = useState('')
  const [selectedId, setSelectedId] = useState('')
  const [filter, setFilter] = useState('all')
  const [busy, setBusy] = useState('')
  const [renameId, setRenameId] = useState('')
  const [renameTitle, setRenameTitle] = useState('')

  async function load() {
    try {
      const rows = await teams.checklists(teamId)
      setLists(rows)
      setError('')
      setSelectedId((current) => current && rows.some((row) => row.id === current) ? current : rows[0]?.id || '')
    } catch (err) {
      setError(err.message)
    }
  }
  useEffect(() => { load() }, [teamId])
  const selected = lists?.find((list) => list.id === selectedId)
  const visibleItems = useMemo(() => (selected?.items || []).filter((item) => {
    if (filter === 'mine') return String(item.assignee_id) === String(profile.id)
    if (filter === 'open') return !item.done
    if (filter === 'done') return item.done
    return true
  }), [filter, profile.id, selected])

  async function action(key, fn, success) {
    setBusy(key)
    try {
      await fn()
      if (success) toast.success(success)
      await load()
    } catch (err) {
      toast.error(err.message)
    } finally {
      setBusy('')
    }
  }
  async function createChecklist(event) {
    event.preventDefault()
    if (!title.trim()) return
    await action('create', async () => {
      const created = await teams.createChecklist(teamId, { title: title.trim() })
      setSelectedId(created.id)
      setTitle('')
    }, 'Checklist created.')
  }
  async function addItem(event) {
    event.preventDefault()
    if (!itemText.trim() || !selected) return
    await action('item', async () => {
      await teams.addChecklistItem(teamId, selected.id, {
        text: itemText.trim(),
        assignee_id: assignee || null,
        due_date: dueDate || null,
      })
      setItemText('')
      setAssignee('')
      setDueDate('')
    }, 'Checklist item added.')
  }

  return (
    <div className="space-y-4 max-w-4xl">
      <form className="card p-4 flex flex-wrap gap-3 items-end" onSubmit={createChecklist}>
        <Field label="New checklist">{(props) => <input {...props} className="input" maxLength={100} value={title} onChange={(event) => setTitle(event.target.value)} placeholder="For example: Demo day" />}</Field>
        <Button type="submit" loading={busy === 'create'} disabled={!title.trim()}>Create checklist</Button>
      </form>
      {error && <ErrorBox message={error} onRetry={load} />}
      {lists && lists.length === 0 && <EmptyState title="No checklists yet">Create a checklist and add the small tasks your team can share.</EmptyState>}
      {lists?.length > 0 && (
        <div className="flex flex-wrap gap-2" role="tablist" aria-label="Team checklists">
          {lists.map((list) => <button key={list.id} role="tab" aria-selected={selectedId === list.id} className={`chip ${selectedId === list.id ? 'chip-on' : ''}`} onClick={() => setSelectedId(list.id)}>{list.title}</button>)}
        </div>
      )}
      {selected && (
        <section className="card p-4 sm:p-5 space-y-4">
          <div className="flex flex-wrap items-start gap-2">
            {renameId === selected.id ? (
              <form className="flex flex-1 gap-2" onSubmit={(event) => { event.preventDefault(); action('rename', () => teams.renameChecklist(teamId, selected.id, { title: renameTitle.trim() }), 'Checklist renamed.'); setRenameId('') }}>
                <Field label="Checklist title">{(props) => <input {...props} className="input" maxLength={100} value={renameTitle} onChange={(event) => setRenameTitle(event.target.value)} />}</Field>
                <Button size="sm" type="submit" loading={busy === 'rename'}>Save</Button>
                <Button size="sm" variant="secondary" onClick={() => setRenameId('')}>Cancel</Button>
              </form>
            ) : (
              <>
                <h2 className="!text-lg flex-1">{selected.title}</h2>
                <Button size="sm" variant="secondary" onClick={() => { setRenameId(selected.id); setRenameTitle(selected.title) }}>Rename</Button>
                {isLead && <Button size="sm" variant="danger" loading={busy === 'delete'} onClick={() => action('delete', () => teams.deleteChecklist(teamId, selected.id), 'Checklist deleted.')}>Delete checklist</Button>}
              </>
            )}
          </div>
          <div>
            <p className="text-sm font-medium">{selected.progress.done} of {selected.progress.total} done</p>
            <div className="mt-1 h-2 rounded-full bg-brand-100 overflow-hidden" role="progressbar" aria-label="Checklist progress" aria-valuemin={0} aria-valuemax={selected.progress.total} aria-valuenow={selected.progress.done}>
              <div className="h-full bg-brand-600" style={{ width: `${selected.progress.total ? selected.progress.done / selected.progress.total * 100 : 0}%` }} />
            </div>
          </div>
          <div role="tablist" aria-label="Filter checklist items" className="flex flex-wrap gap-2">
            {[['all', 'All'], ['mine', 'Mine'], ['open', 'Open'], ['done', 'Done']].map(([key, label]) => <button key={key} role="tab" aria-selected={filter === key} className={`chip ${filter === key ? 'chip-on' : ''}`} onClick={() => setFilter(key)}>{label}</button>)}
          </div>
          <form className="grid sm:grid-cols-[1fr_12rem_10rem_auto] gap-2 items-end" onSubmit={addItem}>
            <Field label="Checklist item">{(props) => <input {...props} className="input" maxLength={300} value={itemText} onChange={(event) => setItemText(event.target.value)} placeholder="Add an item" />}</Field>
            <Field label="Assign to">{(props) => <select {...props} className="input" value={assignee} onChange={(event) => setAssignee(event.target.value)}><option value="">Unassigned</option>{members.map((member) => <option key={member.student_id} value={member.student_id}>{member.name}</option>)}</select>}</Field>
            <Field label="Due date">{(props) => <input {...props} className="input" type="date" value={dueDate} onChange={(event) => setDueDate(event.target.value)} />}</Field>
            <Button type="submit" loading={busy === 'item'} disabled={!itemText.trim()}>Add</Button>
          </form>
          {visibleItems.length === 0 && <p className="text-sm text-ink-soft">No items in this filter.</p>}
          <ul className="divide-y divide-brand-100">
            {visibleItems.map((item, index) => (
              <li key={item.id} className="py-3 flex items-start gap-3">
                <input type="checkbox" className="mt-1 h-5 w-5 accent-brand-600" checked={item.done} aria-label={`Complete ${item.text}`}
                       onChange={(event) => action(item.id, () => teams.updateChecklistItem(teamId, selected.id, item.id, { done: event.target.checked }))} />
                <div className="flex-1 min-w-0">
                  <p className={`${item.done ? 'line-through text-ink-soft' : 'font-medium'} break-words`}>{item.text}</p>
                  <p className="text-xs text-ink-soft mt-1">
                    {item.assignee_name ? `Assigned to ${item.assignee_name}. ` : ''}
                    {item.due_date ? `Due ${new Date(`${item.due_date}T00:00:00`).toLocaleDateString()}. ` : ''}
                    {item.done_by_name ? `Completed by ${item.done_by_name} ${timeAgo(item.done_at)}.` : ''}
                  </p>
                  <label className="sr-only" htmlFor={`assignee-${item.id}`}>Assignee for {item.text}</label>
                  <select id={`assignee-${item.id}`} className="input !w-auto !py-1 !mt-2 text-sm" value={item.assignee_id || ''}
                          onChange={(event) => action(item.id, () => teams.updateChecklistItem(teamId, selected.id, item.id, { assignee_id: event.target.value || null }))}>
                    <option value="">Unassigned</option>{members.map((member) => <option key={member.student_id} value={member.student_id}>{member.name}</option>)}
                  </select>
                </div>
                <div className="flex gap-1">
                  <Button size="sm" variant="ghost" aria-label={`Move ${item.text} up`} disabled={index === 0 || busy === item.id}
                          onClick={() => action(item.id, () => teams.updateChecklistItem(teamId, selected.id, item.id, { position: visibleItems[index - 1].position }))}>↑</Button>
                  <Button size="sm" variant="ghost" aria-label={`Move ${item.text} down`} disabled={index === visibleItems.length - 1 || busy === item.id}
                          onClick={() => action(item.id, () => teams.updateChecklistItem(teamId, selected.id, item.id, { position: visibleItems[index + 1].position }))}>↓</Button>
                  <Button size="sm" variant="ghost" aria-label={`Delete ${item.text}`} loading={busy === `delete-${item.id}`}
                          onClick={() => action(`delete-${item.id}`, () => teams.deleteChecklistItem(teamId, selected.id, item.id))}>Delete</Button>
                </div>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  )
}

function NotesPanel({ teamId, isLead }) {
  const toast = useToast()
  const [notes, setNotes] = useState(null)
  const [selectedId, setSelectedId] = useState('')
  const [draft, setDraft] = useState({ title: '', body: '' })
  const [dirty, setDirty] = useState(false)
  const [status, setStatus] = useState('')
  const [error, setError] = useState('')
  const [conflict, setConflict] = useState(null)
  const [createTitle, setCreateTitle] = useState('')
  const [busy, setBusy] = useState(false)
  const current = notes?.find((note) => note.id === selectedId)

  async function load() {
    try {
      const rows = await teams.notes(teamId)
      setNotes(rows)
      setError('')
      setSelectedId((id) => id && rows.some((note) => note.id === id) ? id : rows[0]?.id || '')
      const currentNote = rows.find((note) => note.id === selectedId)
      if (currentNote && !dirty) setDraft({ title: currentNote.title, body: currentNote.body })
      else if (currentNote && dirty && current && currentNote.version > current.version) {
        setConflict({ latest: currentNote, local: draft })
      }
    } catch (err) {
      setError(err.message)
    }
  }
  useEffect(() => { load() }, [teamId])
  useEffect(() => {
    const note = notes?.find((item) => item.id === selectedId)
    if (note && !dirty) setDraft({ title: note.title, body: note.body })
  }, [notes, selectedId, dirty])
  useEffect(() => {
    const timer = setInterval(load, 5000)
    return () => clearInterval(timer)
  }, [teamId, selectedId, dirty])

  async function createNote(event) {
    event.preventDefault()
    if (!createTitle.trim()) return
    setBusy(true)
    try {
      const note = await teams.createNote(teamId, { title: createTitle.trim(), body: '' })
      setCreateTitle('')
      setNotes((rows) => [note, ...(rows || [])])
      setSelectedId(note.id)
      setDraft({ title: note.title, body: note.body })
      setDirty(false)
    } catch (err) {
      toast.error(err.message)
    } finally {
      setBusy(false)
    }
  }

  async function save(latestVersion = current?.version, mergedDraft = draft) {
    if (!current || latestVersion == null) return
    setStatus('Saving…')
    try {
      const saved = await teams.updateNote(teamId, current.id, { ...mergedDraft, version: latestVersion })
      setNotes((rows) => rows.map((note) => note.id === saved.id ? saved : note))
      setDraft({ title: saved.title, body: saved.body })
      setDirty(false)
      setConflict(null)
      setStatus('Saved')
    } catch (err) {
      if (err.status === 409 && err.detail?.latest) {
        setConflict({ latest: err.detail.latest, local: mergedDraft })
        setStatus('Review changes')
      } else {
        setError(err.message)
        setStatus('Not saved')
      }
    }
  }
  useEffect(() => {
    if (!dirty || !current || conflict) return undefined
    setStatus('Saving…')
    const timer = setTimeout(() => save(current.version, draft), 1500)
    return () => clearTimeout(timer)
  }, [draft, dirty, current?.version, conflict])

  function chooseNote(id) {
    setSelectedId(id)
    const note = notes.find((item) => item.id === id)
    setDraft({ title: note.title, body: note.body })
    setDirty(false)
    setConflict(null)
  }

  return (
    <div className="max-w-4xl space-y-4">
      <form className="card p-4 flex flex-wrap gap-3 items-end" onSubmit={createNote}>
        <Field label="New note">{(props) => <input {...props} className="input" maxLength={100} value={createTitle} onChange={(event) => setCreateTitle(event.target.value)} placeholder="For example: Design decisions" />}</Field>
        <Button type="submit" loading={busy} disabled={!createTitle.trim()}>Create note</Button>
      </form>
      {error && <ErrorBox message={error} onRetry={load} />}
      {notes?.length === 0 && <EmptyState title="No shared notes yet">Create a note for decisions, research, or meeting outcomes.</EmptyState>}
      {notes?.length > 0 && (
        <>
          <div role="tablist" aria-label="Team notes" className="flex flex-wrap gap-2">
            {notes.map((note) => <button key={note.id} role="tab" aria-selected={selectedId === note.id} className={`chip ${selectedId === note.id ? 'chip-on' : ''}`} onClick={() => chooseNote(note.id)}>{note.title}</button>)}
          </div>
          {current && (
            <section className="card p-4 sm:p-5 space-y-3">
              <Field label="Note title">{(props) => <input {...props} className="input" maxLength={100} value={draft.title} onChange={(event) => { setDraft((value) => ({ ...value, title: event.target.value })); setDirty(true) }} />}</Field>
              <Field label="Shared note">{(props) => <textarea {...props} className="input" rows={12} maxLength={20000} value={draft.body} onChange={(event) => { setDraft((value) => ({ ...value, body: event.target.value })); setDirty(true) }} />}</Field>
              <div className="flex flex-wrap justify-between gap-2 text-sm text-ink-soft">
                <span role="status">{status || 'Saved'}{current.updated_by_name ? ` · Edited by ${current.updated_by_name} ${timeAgo(current.updated_at)}` : ''}</span>
                {isLead && <Button size="sm" variant="danger" onClick={async () => { if (!window.confirm(`Delete “${current.title}”?`)) return; try { await teams.deleteNote(teamId, current.id); await load(); toast.success('Note deleted.') } catch (err) { toast.error(err.message) } }}>Delete note</Button>}
              </div>
            </section>
          )}
        </>
      )}
      {conflict && (
        <Modal title="Someone else edited this note" onClose={() => setConflict(null)}
               footer={<><Button variant="secondary" onClick={() => { setNotes((rows) => rows.map((note) => note.id === conflict.latest.id ? conflict.latest : note)); setDraft({ title: conflict.latest.title, body: conflict.latest.body }); setDirty(false); setConflict(null) }}>Use latest</Button>
                 <Button onClick={() => save(conflict.latest.version, draft)}>Save merged version</Button></>}>
          <p className="text-sm mb-3">Review the latest text below, then edit your draft before saving. Your changes have not been overwritten.</p>
          <div className="rounded-xl bg-brand-50 p-3 mb-3"><p className="font-medium">{conflict.latest.title}</p><p className="whitespace-pre-wrap text-sm mt-1">{conflict.latest.body}</p></div>
          <Field label="Merged title">{(props) => <input {...props} className="input" value={draft.title} onChange={(event) => setDraft((value) => ({ ...value, title: event.target.value }))} />}</Field>
          <Field label="Merged text">{(props) => <textarea {...props} className="input" rows={6} value={draft.body} onChange={(event) => setDraft((value) => ({ ...value, body: event.target.value }))} />}</Field>
          <p className="text-sm text-ink-soft">Your changes are saved only after you confirm the merged version.</p>
        </Modal>
      )}
    </div>
  )
}

function ActivityPanel({ teamId }) {
  const [activity, setActivity] = useState(null)
  const [error, setError] = useState('')
  async function load() {
    try {
      setActivity(await teams.activity(teamId))
      setError('')
    } catch (err) {
      setError(err.message)
    }
  }
  useEffect(() => {
    load()
    const timer = setInterval(load, 5000)
    return () => clearInterval(timer)
  }, [teamId])
  if (error) return <ErrorBox message={error} onRetry={load} />
  if (!activity) return <Spinner />
  if (!activity.length) return <EmptyState title="No activity yet">Changes to your shared team workspace will show up here.</EmptyState>
  return <ol className="card p-4 divide-y divide-brand-100 max-w-3xl">{activity.map((entry) => <li key={entry.id} className="py-3 first:pt-0 last:pb-0"><p>{entry.summary}</p><p className="text-sm text-ink-soft">{entry.actor_name || 'A former member'} · {timeAgo(entry.created_at)}</p></li>)}</ol>
}

function TeamChat({ conversationId }) {
  const { profile } = useAuth()
  const toast = useToast()
  const [conversation, setConversation] = useState(null)
  const [messages, setMessages] = useState([])
  const [draft, setDraft] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [menuId, setMenuId] = useState('')
  const [report, setReport] = useState(null)
  const [reason, setReason] = useState('spam')
  const [reportDetails, setReportDetails] = useState('')
  const [busyMessage, setBusyMessage] = useState(false)
  const cursor = useRef('')
  const listRef = useRef(null)

  useEffect(() => {
    if (!conversationId) return undefined
    let active = true
    let timer
    let first = true
    cursor.current = ''
    async function poll() {
      try {
        const rows = await chats.list()
        const conversationRow = rows.find((item) => String(item.id) === String(conversationId))
        if (active) setConversation(conversationRow || null)
        const incoming = await chats.messages(conversationId, first ? undefined : cursor.current || undefined)
        if (!active) return
        if (first) {
          setMessages(incoming)
          first = false
        } else if (incoming.length) setMessages((items) => [...items, ...incoming.filter((message) => !items.some((item) => item.id === message.id))])
        if (incoming.length) cursor.current = String(incoming[incoming.length - 1].id)
        await chats.read(conversationId)
        setError('')
      } catch (err) {
        if (active) setError(err.message)
      }
    }
    function schedule() {
      if (timer) clearInterval(timer)
      timer = setInterval(poll, document.visibilityState === 'hidden' ? 10000 : 3000)
    }
    poll()
    schedule()
    document.addEventListener('visibilitychange', schedule)
    return () => {
      active = false
      if (timer) clearInterval(timer)
      document.removeEventListener('visibilitychange', schedule)
    }
  }, [conversationId])
  useEffect(() => { if (listRef.current) listRef.current.scrollTop = listRef.current.scrollHeight }, [messages])

  async function send(event) {
    event.preventDefault()
    if (!draft.trim() || !conversation?.can_send || busy) return
    setBusy(true)
    try {
      const message = await chats.send(conversationId, draft.trim())
      setMessages((items) => [...items, { ...message, deleted: false }])
      setDraft('')
    } catch (err) {
      toast.error(`Message not sent: ${err.message}`)
    } finally {
      setBusy(false)
    }
  }
  async function deleteMessage(message) {
    setBusyMessage(true)
    try {
      await chats.deleteMessage(message.id)
      setMessages((items) => items.map((item) => item.id === message.id ? { ...item, body: null, deleted: true } : item))
      setMenuId('')
      toast.success('Message deleted.')
    } catch (err) {
      toast.error(err.message)
    } finally {
      setBusyMessage(false)
    }
  }
  async function reportMessage() {
    if (!report) return
    setBusyMessage(true)
    try {
      await chats.reportMessage(report.id, { reason, details: reportDetails.trim() || null })
      toast.success('Thank you. We recorded your report.')
      setReport(null)
      setReportDetails('')
    } catch (err) {
      toast.error(err.message)
    } finally {
      setBusyMessage(false)
    }
  }
  if (!conversationId) return <EmptyState title="Team chat is unavailable">This team has no chat conversation yet. Refresh the workspace or ask the team lead.</EmptyState>
  return (
    <section className="card max-w-4xl flex flex-col min-h-[26rem]">
      <div className="p-3 border-b border-brand-100 flex justify-between gap-2"><h2 className="!text-lg">Team chat</h2><Link to={`/messages?conversation=${conversationId}`} className="text-sm">Open all messages</Link></div>
      <div ref={listRef} className="flex-1 max-h-[28rem] overflow-y-auto p-4 space-y-2" aria-live="polite">
        {error && <ErrorBox message={error} />}
        {messages.length === 0 && <p className="rounded-xl bg-brand-50 p-3 text-sm text-ink-soft">Start respectfully. Share only information you are comfortable with your teammates seeing.</p>}
        {messages.map((message) => (
          <article key={message.id} className={`flex ${String(message.sender_id) === String(profile.id) ? 'justify-end' : 'justify-start'}`}>
            <div className="relative max-w-[85%] rounded-2xl bg-brand-100 px-3 py-2">
              <p className="whitespace-pre-wrap break-words">{message.deleted ? 'Message deleted' : message.body}</p>
              {!message.deleted && (
                <div className="relative flex justify-end mt-1">
                  <button type="button" className="btn-ghost !p-1 !min-h-7" aria-label="Message options" aria-expanded={menuId === message.id}
                          onClick={() => setMenuId((current) => current === message.id ? '' : message.id)}>
                    <MoreVertical size={16} aria-hidden="true" />
                  </button>
                  {menuId === message.id && (
                    <div className="absolute right-0 bottom-full z-10 card p-1 min-w-32">
                      {String(message.sender_id) === String(profile.id)
                        ? <button type="button" className="btn-ghost btn-sm w-full !justify-start" disabled={busyMessage} onClick={() => deleteMessage(message)}><Trash2 size={16} aria-hidden="true" />Delete</button>
                        : <button type="button" className="btn-ghost btn-sm w-full !justify-start" onClick={() => { setReport(message); setMenuId('') }}>Report</button>}
                    </div>
                  )}
                </div>
              )}
            </div>
          </article>
        ))}
      </div>
      {conversation && !conversation.can_send && <p className="px-4 pb-2 text-sm text-amber-900">This chat is read-only.</p>}
      <form className="p-3 border-t border-brand-100 flex gap-2 items-end" onSubmit={send}>
        <Field label="Write a team message">{(props) => <textarea {...props} className="input" rows={2} maxLength={1000} value={draft} disabled={!conversation?.can_send || busy} onChange={(event) => setDraft(event.target.value)} onKeyDown={(event) => { if (event.key === 'Enter' && !event.shiftKey) { event.preventDefault(); event.currentTarget.form.requestSubmit() } }} />}</Field>
        <Button type="submit" loading={busy} disabled={!draft.trim() || !conversation?.can_send}>Send</Button>
      </form>
      {report && (
        <Modal title="Report message" onClose={() => setReport(null)}
               footer={<><Button variant="secondary" onClick={() => setReport(null)}>Cancel</Button><Button loading={busyMessage} onClick={reportMessage}>Send report</Button></>}>
          <div className="space-y-4">
            <Field label="What is the problem?">{(props) => <select {...props} className="input" value={reason} onChange={(event) => setReason(event.target.value)}>{REPORT_REASONS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select>}</Field>
            <Field label="Details (optional)">{(props) => <textarea {...props} className="input" rows={3} maxLength={500} value={reportDetails} onChange={(event) => setReportDetails(event.target.value)} />}</Field>
          </div>
        </Modal>
      )}
    </section>
  )
}

export default function WorkspaceCollaboration({ tab, teamId, detail, isLead }) {
  if (tab === 'checklists') return <ChecklistPanel teamId={teamId} members={detail.members} isLead={isLead} />
  if (tab === 'notes') return <NotesPanel teamId={teamId} isLead={isLead} />
  if (tab === 'activity') return <ActivityPanel teamId={teamId} />
  if (tab === 'chat') return <TeamChat conversationId={detail.team_chat_id} />
  return null
}
