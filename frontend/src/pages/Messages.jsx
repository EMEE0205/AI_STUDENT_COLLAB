import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { MessageSquare, MoreVertical, Send, Trash2 } from 'lucide-react'
import { chats } from '../api/endpoints'
import { useAuth } from '../auth/AuthContext'
import { useToast } from '../components/Toast'
import { Button, EmptyState, ErrorBox, Field, Modal, PageHeader, Spinner, timeAgo } from '../components/ui'
import { useDocumentTitle } from '../hooks'

const REASONS = [['spam', 'Spam'], ['fake_profile', 'Fake profile'], ['harassment', 'Harassment'], ['inappropriate', 'Inappropriate content'], ['other', 'Something else']]

function dayLabel(value) {
  return new Date(value).toLocaleDateString(undefined, { weekday: 'long', month: 'short', day: 'numeric' })
}

export default function Messages() {
  useDocumentTitle('Messages')
  const { profile } = useAuth()
  const toast = useToast()
  const [search, setSearch] = useSearchParams()
  const [conversations, setConversations] = useState(null)
  const [listError, setListError] = useState('')
  const [selectedId, setSelectedId] = useState(search.get('conversation') || '')
  const [messages, setMessages] = useState([])
  const [messagesError, setMessagesError] = useState('')
  const [threadRetry, setThreadRetry] = useState(0)
  const [loadingMessages, setLoadingMessages] = useState(false)
  const [draft, setDraft] = useState('')
  const [failedDraft, setFailedDraft] = useState('')
  const [sending, setSending] = useState(false)
  const [menuId, setMenuId] = useState('')
  const [report, setReport] = useState(null)
  const [reason, setReason] = useState('spam')
  const [reportDetails, setReportDetails] = useState('')
  const [busyMessage, setBusyMessage] = useState(false)
  const threadRef = useRef(null)
  const cursorRef = useRef('')

  const selected = useMemo(() => conversations?.find((item) => String(item.id) === String(selectedId)), [conversations, selectedId])

  async function loadConversations() {
    try {
      const rows = await chats.list()
      setConversations(rows)
      setListError('')
      setSelectedId((current) => current && rows.some((row) => String(row.id) === current)
        ? current : String(rows[0]?.id || ''))
    } catch (err) {
      setListError(err.message)
    }
  }

  useEffect(() => {
    loadConversations()
    const timer = setInterval(loadConversations, 15000)
    return () => clearInterval(timer)
  }, [])

  useEffect(() => {
    const fromUrl = search.get('conversation')
    if (fromUrl && conversations?.some((item) => String(item.id) === fromUrl)) setSelectedId(fromUrl)
  }, [search, conversations])

  useEffect(() => {
    if (!selectedId) {
      setMessages([])
      return undefined
    }
    let active = true
    let timer
    let first = true
    cursorRef.current = ''
    setMessages([])
    setMessagesError('')
    setLoadingMessages(true)

    async function poll() {
      try {
        const incoming = await chats.messages(selectedId, first ? undefined : cursorRef.current || undefined)
        if (!active) return
        if (first) {
          setMessages(incoming)
          first = false
        } else if (incoming.length) {
          setMessages((current) => {
            const merged = new Map(current.map((message) => [String(message.id), message]))
            incoming.forEach((message) => merged.set(String(message.id), message))
            return [...merged.values()].sort((a, b) => new Date(a.created_at) - new Date(b.created_at))
          })
        }
        if (incoming.length) cursorRef.current = String(incoming[incoming.length - 1].id)
        await chats.read(selectedId)
        setMessagesError('')
      } catch (err) {
        if (active) setMessagesError(err.message)
      } finally {
        if (active) setLoadingMessages(false)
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
  }, [selectedId, threadRetry])

  useEffect(() => {
    const thread = threadRef.current
    if (thread) thread.scrollTop = thread.scrollHeight
  }, [messages])

  async function send(body = draft) {
    const text = body.trim()
    if (!text || !selected || !selected.can_send || sending) return
    setSending(true)
    setFailedDraft('')
    try {
      const message = await chats.send(selected.id, text)
      setMessages((current) => [...current.filter((item) => String(item.id) !== String(message.id)), { ...message, deleted: false }])
      setDraft('')
      setFailedDraft('')
      await loadConversations()
    } catch (err) {
      setFailedDraft(text)
      toast.error('Message not sent. Retry when you are ready.')
    } finally {
      setSending(false)
    }
  }

  async function deleteMessage(message) {
    setBusyMessage(true)
    try {
      await chats.deleteMessage(message.id)
      setMessages((current) => current.map((item) => item.id === message.id ? { ...item, body: null, deleted: true } : item))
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

  const groupedMessages = useMemo(() => {
    const result = []
    let previousDay = ''
    for (const message of messages) {
      const currentDay = new Date(message.created_at).toDateString()
      if (currentDay !== previousDay) {
        result.push({ type: 'day', id: `day-${currentDay}`, label: dayLabel(message.created_at) })
        previousDay = currentDay
      }
      result.push({ type: 'message', ...message })
    }
    return result
  }, [messages])

  return (
    <div>
      <PageHeader title="Messages">Private chats are available to connected students and current team members.</PageHeader>
      <div className="grid lg:grid-cols-[18rem_1fr] gap-4 min-h-[65vh]">
        <aside className="card p-3" aria-label="Conversations">
          <h2 className="!text-lg px-2 py-1">Conversations</h2>
          {listError && <ErrorBox message={listError} onRetry={loadConversations} />}
          {!conversations && !listError && <Spinner />}
          {conversations?.length === 0 && <p className="text-sm text-ink-soft p-2">Your accepted connections and team chats appear here.</p>}
          <ul className="mt-2 space-y-1">
            {conversations?.map((conversation) => (
              <li key={conversation.id}>
                <button type="button" className={`w-full text-left rounded-xl p-3 min-h-[64px] ${String(selectedId) === String(conversation.id) ? 'bg-brand-100' : 'hover:bg-brand-50'}`}
                        aria-current={String(selectedId) === String(conversation.id) ? 'true' : undefined}
                        onClick={() => {
                          setSelectedId(String(conversation.id))
                          setSearch({ conversation: String(conversation.id) })
                        }}>
                  <span className="flex items-center gap-2 font-medium">
                    {conversation.kind === 'team' ? <MessageSquare size={16} aria-hidden="true" /> : null}
                    <span className="truncate">{conversation.title}</span>
                    {conversation.unread_count > 0 && <span className="ml-auto rounded-full bg-brand-600 px-2 py-0.5 text-xs text-white">{conversation.unread_count}</span>}
                  </span>
                  <span className="block truncate text-xs text-ink-soft mt-1">
                    {conversation.last_message?.body || (conversation.kind === 'team' ? 'Team chat' : 'Start a conversation')}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </aside>

        <section className="card flex flex-col min-h-[65vh]" aria-label="Message thread">
          {!selected ? (
            <EmptyState title="Choose a conversation">Select a chat from the list, or connect with a student to start one.</EmptyState>
          ) : (
            <>
              <header className="p-4 border-b border-brand-100">
                <h2 className="!text-lg">
                  {selected.kind === 'direct' && selected.other_student
                    ? <Link to={`/students/${selected.other_student.id}`}>{selected.title}</Link>
                    : selected.title}
                </h2>
                <p className="text-xs text-ink-soft">Messages are visible only to conversation members. No files or images.</p>
              </header>
              <div ref={threadRef} className="flex-1 overflow-y-auto p-4 space-y-3 max-h-[55vh]" aria-live="polite">
                {messagesError && <ErrorBox message={messagesError} onRetry={() => setThreadRetry((retry) => retry + 1)} />}
                {loadingMessages && messages.length === 0 && <Spinner label="Loading messages" />}
                {messages.length === 0 && !loadingMessages && (
                  <p className="rounded-xl bg-brand-50 p-3 text-sm text-ink-soft">Start respectfully. Share only information you are comfortable with your teammate seeing.</p>
                )}
                {groupedMessages.map((entry) => entry.type === 'day' ? (
                  <p key={entry.id} className="text-center text-xs text-ink-soft py-2">{entry.label}</p>
                ) : (
                  <article key={entry.id} className={`flex ${String(entry.sender_id) === String(profile.id) ? 'justify-end' : 'justify-start'}`}>
                    <div className={`relative max-w-[85%] rounded-2xl px-3 py-2 ${String(entry.sender_id) === String(profile.id) ? 'bg-brand-100' : 'bg-slate-100'}`}>
                      <p className="whitespace-pre-wrap break-words">{entry.deleted ? 'Message deleted' : entry.body}</p>
                      <div className="flex items-center justify-between gap-5 mt-1">
                        <time className="text-[11px] text-ink-soft" dateTime={entry.created_at}>{timeAgo(entry.created_at)}</time>
                        {!entry.deleted && (
                          <div className="relative">
                            <button type="button" className="btn-ghost !p-1 !min-h-7" aria-label="Message options" aria-expanded={menuId === entry.id}
                                    onClick={() => setMenuId((current) => current === entry.id ? '' : entry.id)}>
                              <MoreVertical size={16} aria-hidden="true" />
                            </button>
                            {menuId === entry.id && (
                              <div className="absolute right-0 bottom-full z-10 card p-1 min-w-32">
                                {String(entry.sender_id) === String(profile.id) ? (
                                  <button className="btn-ghost btn-sm w-full !justify-start" disabled={busyMessage} onClick={() => deleteMessage(entry)}><Trash2 size={16} aria-hidden="true" />Delete</button>
                                ) : (
                                  <button className="btn-ghost btn-sm w-full !justify-start" onClick={() => { setReport(entry); setMenuId('') }}>Report</button>
                                )}
                              </div>
                            )}
                          </div>
                        )}
                      </div>
                    </div>
                  </article>
                ))}
              </div>
              {!selected.can_send && <p className="mx-4 mb-2 rounded-xl bg-amber-50 p-3 text-sm text-amber-900">This chat is read-only because the connection has ended.</p>}
              <form className="p-3 border-t border-brand-100 flex gap-2 items-end" onSubmit={(event) => { event.preventDefault(); send() }}>
                <Field label="Write a message" hint="Enter to send. Shift+Enter for a new line.">
                  {(props) => <textarea {...props} className="input min-h-[44px]" rows={2} maxLength={1000} value={draft}
                    disabled={!selected.can_send || sending} onChange={(event) => setDraft(event.target.value)}
                    onKeyDown={(event) => { if (event.key === 'Enter' && !event.shiftKey) { event.preventDefault(); send() } }} />}
                </Field>
                <Button type="submit" disabled={!selected.can_send || !draft.trim()} loading={sending} aria-label="Send message"><Send size={18} aria-hidden="true" /></Button>
              </form>
              {failedDraft && (
                <div className="px-4 pb-3 flex items-center justify-between gap-2" role="alert">
                  <span className="text-sm text-red-800">Message not sent.</span>
                  <Button size="sm" variant="secondary" disabled={sending} onClick={() => send(failedDraft)}>Retry</Button>
                </div>
              )}
            </>
          )}
        </section>
      </div>

      {report && (
        <Modal title="Report message" onClose={() => setReport(null)}
               footer={<><Button variant="secondary" onClick={() => setReport(null)}>Cancel</Button><Button loading={busyMessage} onClick={reportMessage}>Send report</Button></>}>
          <div className="space-y-4">
            <Field label="What is the problem?">{(props) => <select {...props} className="input" value={reason} onChange={(event) => setReason(event.target.value)}>{REASONS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select>}</Field>
            <Field label="Details (optional)">{(props) => <textarea {...props} className="input" rows={3} maxLength={500} value={reportDetails} onChange={(event) => setReportDetails(event.target.value)} />}</Field>
          </div>
        </Modal>
      )}
    </div>
  )
}
