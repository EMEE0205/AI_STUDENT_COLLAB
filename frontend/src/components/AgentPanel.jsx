import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { ArrowRight, Check, Loader2, Mic, Send, Minus, ShieldCheck, Sparkles, Square, Undo2, Volume2, VolumeX, X } from 'lucide-react'
import { agent, streamChat } from '../agent/agentApi'
import { useVoice } from '../agent/useVoice'
import Skye, { useSleepy } from './Skye'

const PRIVACY_KEY = 'aceteamup.voicePrivacyOk'
const SPEAK_KEY = 'aceteamup.speakReplies'
const HIDDEN_KEY = 'aceteamup.skyeMinimised'
const MAX_AGENT_MESSAGE_CHARS = 4000
const POP_PARTICLES = [
  [-112, -72, 7], [-86, -118, 6], [-38, -138, 9], [12, -126, 6],
  [62, -112, 8], [112, -74, 6], [132, -18, 7], [118, 44, 5],
  [82, 106, 8], [28, 132, 6], [-28, 126, 7], [-82, 102, 5],
  [-126, 48, 8], [-140, -12, 6], [-118, -42, 5], [-58, -92, 7],
]
const STARTERS = [
  'Find me a backend teammate',
  'What skills is my team missing?',
  'How does the match score work?',
  'Open my invitations',
]
const UUID = '[0-9a-fA-F-]{36}'

function readFlag(key) {
  try {
    return localStorage.getItem(key) === '1'
  } catch {
    return false
  }
}
function writeFlag(key, on) {
  try {
    localStorage.setItem(key, on ? '1' : '0')
  } catch {
    /* storage unavailable: the choice just will not be remembered */
  }
}

function pageContext(pathname) {
  const ctx = { path: pathname }
  const team = pathname.match(new RegExp(`^/teams/(${UUID})$`))
  const student = pathname.match(new RegExp(`^/students/(${UUID})$`))
  if (team) ctx.team_id = team[1]
  if (student) ctx.student_id = student[1]
  return ctx
}

/* ---------------------------------------------------------------- a change waiting for Confirm */
function ActionCard({ action }) {
  const [state, setState] = useState(action.state || 'pending') // pending | running | done | cancelled | undone
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const [undoable, setUndoable] = useState(false)
  const timer = useRef(null)
  useEffect(() => () => clearTimeout(timer.current), [])

  async function run(fn, next) {
    setError('')
    setState('running')
    try {
      const res = await fn(action.action_id)
      setMessage(res.message || '')
      setState(next)
      return res
    } catch (err) {
      setError(err.message)
      setState('pending')
      return null
    }
  }
  async function confirm() {
    const res = await run(agent.confirm, 'done')
    if (res?.undoable) {
      setUndoable(true)
      timer.current = setTimeout(() => setUndoable(false), (res.undo_expires_in || 0) * 1000)
    }
  }
  async function undo() {
    setUndoable(false)
    await run(agent.undo, 'undone')
  }

  return (
    <section className="mt-3 rounded-xl border border-brand-300 bg-brand-50 p-3" aria-label="Change waiting for your confirmation">
      <p className="text-xs font-semibold uppercase tracking-wide text-brand-800">
        {state === 'done' ? 'Done' : state === 'undone' ? 'Undone' : state === 'cancelled' ? 'Cancelled' : 'Please confirm'}
      </p>
      <p className="font-medium mt-0.5">{action.summary}</p>
      <ul className="mt-1 text-sm text-ink-soft list-disc pl-5 space-y-0.5">
        {action.details.map((d) => <li key={d}>{d}</li>)}
      </ul>
      {action.undo_note && state !== 'cancelled' && <p className="text-xs text-ink-soft mt-1">{action.undo_note}</p>}
      {error && <p role="alert" className="text-sm text-red-800 mt-2">{error}</p>}
      {message && <p role="status" className="text-sm text-green-800 mt-2">{message}</p>}
      {(state === 'pending' || state === 'running') && (
        <div className="mt-2 flex gap-2">
          <button className="btn-primary btn-sm" onClick={confirm} disabled={state === 'running'}>
            {state === 'running' ? <Loader2 className="animate-spin" size={16} aria-hidden="true" /> : <Check size={16} aria-hidden="true" />}
            Confirm
          </button>
          <button className="btn-secondary btn-sm" disabled={state === 'running'} onClick={() => run(agent.cancel, 'cancelled')}>
            Cancel
          </button>
        </div>
      )}
      {state === 'done' && undoable && (
        <button className="btn-secondary btn-sm mt-2" onClick={undo}><Undo2 size={16} aria-hidden="true" />Undo</button>
      )}
    </section>
  )
}

/* ---------------------------------------------------------------- the four-part answer */
function Section({ title, children }) {
  return (
    <div className="mt-2">
      <h4 className="text-xs font-semibold uppercase tracking-wide text-brand-800">{title}</h4>
      {children}
    </div>
  )
}

function Reply({ reply }) {
  const [details, setDetails] = useState(false)
  const hasDetails = !!reply.reasoning || reply.data_used?.length > 0
  return (
    <div>
      {reply.mode === 'rule_based' && <span className="tag-warn mb-1">Basic mode</span>}
      <p className="whitespace-pre-wrap leading-relaxed">{reply.result}</p>
      {hasDetails && (
        <button type="button" className="btn-ghost btn-sm mt-1 -ml-3" aria-expanded={details} onClick={() => setDetails((d) => !d)}>
          {details ? 'Show less' : 'More information'}
        </button>
      )}
      {details && reply.reasoning && <p className="mt-2 whitespace-pre-wrap text-sm leading-relaxed">{reply.reasoning}</p>}
      {details && reply.data_used?.length > 0 && (
        <div className="mt-3 rounded-xl bg-white/70 px-3 py-2">
          <p className="text-xs font-semibold text-brand-800">What SKYE used</p>
          <ul className="mt-1 text-xs text-ink-soft list-disc pl-4">{reply.data_used.map((d) => <li key={d}>{d}</li>)}</ul>
        </div>
      )}
      {reply.caveat?.length > 0 && (
        <div className="mt-3 text-xs text-ink-soft">
          {reply.caveat.map((c) => <p key={c}>{c}</p>)}
        </div>
      )}
      {reply.pending_actions?.map((a) => <ActionCard key={a.action_id} action={a} />)}
    </div>
  )
}

/* ---------------------------------------------------------------- the panel */
export default function AgentPanel({ open: controlledOpen, onOpenChange } = {}) {
  const navigate = useNavigate()
  const location = useLocation()
  const [localOpen, setLocalOpen] = useState(false)
  const open = controlledOpen ?? localOpen
  const setOpen = onOpenChange ?? setLocalOpen
  const [messages, setMessages] = useState([]) // {id, role, text} | {id, role:'assistant', reply|draft|status|error}
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const [mode, setMode] = useState(null)
  const [messageLimit, setMessageLimit] = useState(MAX_AGENT_MESSAGE_CHARS)
  const [speakReplies, setSpeakReplies] = useState(() => readFlag(SPEAK_KEY))
  const [privacyOk, setPrivacyOk] = useState(() => readFlag(PRIVACY_KEY))
  const [needPrivacy, setNeedPrivacy] = useState(false)
  const [voiceNote, setVoiceNote] = useState('')
  const [minimised, setMinimised] = useState(() => readFlag(HIDDEN_KEY))
  const [happy, setHappy] = useState(false)
  const [skyePop, setSkyePop] = useState(false)
  const [skyeGone, setSkyeGone] = useState(false)
  const lastTouchTap = useRef({ time: 0, x: 0, y: 0 })
  const sleepy = useSleepy()
  const abortRef = useRef(null)
  const speakRef = useRef(null)
  const listRef = useRef(null)
  const inputRef = useRef(null)
  const nextId = useRef(1)
  const messagesRef = useRef(messages)
  messagesRef.current = messages

  const send = useCallback(async (text, viaVoice = false) => {
    const message = text.trim()
    if (!message || busy) return
    if (message.length > messageLimit) {
      setVoiceNote(`Questions must be ${messageLimit.toLocaleString()} characters or fewer. Please shorten it before sending.`)
      return
    }
    const history = messagesRef.current
      .filter((m) => m.role === 'user' || m.reply)
      .map((m) => ({ role: m.role, text: m.role === 'user' ? m.text : m.reply.text }))
    const id = nextId.current++
    setMessages((ms) => [...ms, { id: `u${id}`, role: 'user', text: message }, { id: `a${id}`, role: 'assistant', draft: '', status: 'Thinking…' }])
    setInput('')
    setBusy(true)
    setVoiceNote('')
    const ctrl = new AbortController()
    abortRef.current = ctrl
    const patch = (fn) => setMessages((ms) => ms.map((m) => (m.id === `a${id}` ? fn(m) : m)))
    try {
      const reply = await streamChat(
        { message, history, context: pageContext(location.pathname), voice: viaVoice },
        (ev) => {
          if (ev.type === 'status') patch((m) => ({ ...m, status: ev.text }))
          if (ev.type === 'tool_start') patch((m) => ({ ...m, status: `${ev.label}…` }))
          if (ev.type === 'token') patch((m) => ({ ...m, draft: (m.draft || '') + ev.text }))
        },
        ctrl.signal,
      )
      patch((m) => ({ id: m.id, role: 'assistant', reply }))
      setMode(reply.mode)
      // Looking things up and opening pages happen at once. Changes wait for the Confirm button.
      reply.ui_actions?.filter((a) => a.type === 'navigate').slice(0, 1).forEach((a) => navigate(a.path))
      if (viaVoice || speakReplies) {
        speakRef.current?.(reply.voice_full_requested ? reply.spoken_full : reply.spoken_summary)
      }
    } catch (err) {
      patch((m) => ({ id: m.id, role: 'assistant', error: err?.name === 'AbortError' ? 'Stopped.' : err.message }))
    } finally {
      setBusy(false)
      abortRef.current = null
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [busy, location.pathname, messageLimit, navigate, speakReplies])

  const voice = useVoice({
    onTranscript: (t) => send(t, true),
    onError: (m) => setVoiceNote(m),
  })
  speakRef.current = voice.speak

  const closeAssistant = useCallback(() => {
    voice.cancelListening()
    voice.stopSpeaking()
    setOpen(false)
  }, [setOpen, voice.cancelListening, voice.stopSpeaking])

  useEffect(() => {
    if (!open) return undefined
    agent.status().then((s) => {
      setMode(s.mode)
      const reportedLimit = Number(s.limits?.message_chars)
      if (Number.isFinite(reportedLimit) && reportedLimit > 0) {
        setMessageLimit(Math.min(MAX_AGENT_MESSAGE_CHARS, reportedLimit))
      }
    }).catch(() => setMode('unavailable'))
    inputRef.current?.focus()
    const onKey = (e) => e.key === 'Escape' && closeAssistant()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, closeAssistant])

  useEffect(() => {
    if (!open) {
      voice.cancelListening()
      voice.stopSpeaking()
    }
  }, [open, voice.cancelListening, voice.stopSpeaking])

  useEffect(() => {
    listRef.current?.scrollTo?.({ top: listRef.current.scrollHeight })
  }, [messages])

  useEffect(() => {
    if (location.pathname === '/') {
      setSkyePop(false)
      setSkyeGone(false)
    }
  }, [location.pathname])

  const last = messages[messages.length - 1]
  const failed = !!voiceNote || (!!last?.error && last.error !== 'Stopped.')
  const answered = last?.reply ? last.id : null
  useEffect(() => {
    if (!answered) return undefined
    setHappy(true)
    const timer = setTimeout(() => setHappy(false), 4000)
    return () => clearTimeout(timer)
  }, [answered])

  const skyeState = voice.listening ? 'listening' : voice.speaking ? 'speaking' : busy ? 'thinking'
    : failed ? 'confused' : happy ? 'happy' : sleepy ? 'sleepy' : 'idle'
  const live = location.pathname === '/' ? 'skye-live' : ''
  const minimise = (on) => {
    setMinimised(on)
    writeFlag(HIDDEN_KEY, on)
  }

  const toggleListening = () => {
    if (voice.listening) {
      voice.cancelListening()
      return
    }
    if (busy || voice.speaking || input.trim()) return
    if (!privacyOk) return setNeedPrivacy(true)
    setVoiceNote('')
    voice.startListening()
  }

  const stopAll = () => {
    abortRef.current?.abort()
    voice.cancelListening()
    voice.stopSpeaking()
  }
  const toggleSpeak = () => {
    const next = !speakReplies
    setSpeakReplies(next)
    writeFlag(SPEAK_KEY, next)
    if (!next) voice.stopSpeaking()
  }
  const acceptPrivacy = () => {
    writeFlag(PRIVACY_KEY, true)
    setPrivacyOk(true)
    setNeedPrivacy(false)
  }

  const popSkye = useCallback(() => {
    if (skyePop || skyeGone) return
    setSkyePop(true)
    window.setTimeout(() => setSkyeGone(true), 900)
  }, [skyePop, skyeGone])

  const handleSkyePointerUp = (event) => {
    if (event.pointerType !== 'touch') return
    const now = Date.now()
    const previous = lastTouchTap.current
    const distance = Math.hypot(event.clientX - previous.x, event.clientY - previous.y)
    if (now - previous.time <= 320 && distance <= 48) popSkye()
    lastTouchTap.current = { time: now, x: event.clientX, y: event.clientY }
  }

  const modeLabel = useMemo(() => (mode === 'ai' ? 'AI' : mode === 'rule_based' ? 'Basic mode'
    : mode === 'unavailable' ? 'Offline' : ''), [mode])

  if (!open) {
    const corner = 'fixed z-40 right-4 bottom-[4.75rem] md:right-6 md:bottom-6'
    if (minimised) {
      return (
        <button className={`${corner} btn-secondary !rounded-full shadow-card text-sm`} onClick={() => minimise(false)}>
          Show SKYE
        </button>
      )
    }
    if (skyeGone) return null
    if (live) {
      return (
        <aside className={`home-skye ${skyePop ? 'home-skye-popping' : ''} ${live}`} aria-label="SKYE companion">
          <button type="button" className="home-skye-cloud" onClick={() => setOpen(true)} aria-label="ASK AI">
            <span>ASK AI</span>
          </button>
          <button type="button"
                  className="home-skye-button"
                  aria-label="SKYE. Double click or double tap to pop."
                  onDoubleClick={popSkye}
                  onPointerUp={handleSkyePointerUp}>
            <span className="home-skye-flight">
              <Skye state={skyeState} className="home-skye-image" />
            </span>
            {skyePop && (
              <span className="home-skye-shatter" aria-hidden="true">
                <svg className="home-skye-cracks" viewBox="0 0 220 220" focusable="false">
                  <path d="M111 24 99 57l17 18-22 21 18 18-13 34" />
                  <path d="m95 96-27-8-16-23" />
                  <path d="m116 75 29-8 17-22" />
                  <path d="m112 114 28 16 19 25" />
                  <path d="m99 148-18 25-2 23" />
                </svg>
                {POP_PARTICLES.map(([x, y, size], index) => (
                  <span key={index} className="home-skye-particle"
                        style={{ '--particle-x': `${x}px`, '--particle-y': `${y}px`, '--particle-size': `${size}px` }} />
                ))}
              </span>
            )}
          </button>
          <p className="home-skye-tagline">The Overall Companion</p>
          <button type="button" className="home-skye-minimise"
                  onClick={() => minimise(true)} aria-label="Minimise SKYE">
            <Minus size={14} aria-hidden="true" />
          </button>
        </aside>
      )
    }
    return (
      <div className={`${corner} ${live} pointer-events-none`}>
        <button type="button" className="pointer-events-auto flex flex-col items-center rounded-2xl" onClick={() => setOpen(true)} aria-label="Open the assistant">
          <span className="skye-fly pointer-events-none block">
            <span className="skye-float block"><Skye state={skyeState} className="w-20 md:w-24" /></span>
          </span>
          <span className="rounded-full bg-white border border-brand-200 px-2 text-xs font-semibold text-brand-800">SKYE</span>
        </button>
        <button type="button" className="pointer-events-auto absolute -top-3 -left-3 h-6 w-6 rounded-full bg-white border border-brand-200 text-brand-800 shadow-card flex items-center justify-center"
                onClick={() => minimise(true)} aria-label="Minimise SKYE">
          <Minus size={14} aria-hidden="true" />
        </button>
      </div>
    )
  }

  return (
    <div role="dialog" aria-label="ACE TeamUp assistant"
         className="skye-assistant fixed z-50 inset-x-0 bottom-0 w-full h-[88dvh] md:inset-x-auto md:right-6 md:bottom-6 md:w-[min(42rem,calc(100vw-3rem))] md:h-[min(48rem,calc(100dvh-3rem))] flex flex-col">
      <header className="skye-assistant-header">
        <span className={`skye-assistant-avatar ${live}`}><Skye state={skyeState} className="w-12" /></span>
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <h2 className="text-base font-bold text-brand-900">SKYE</h2>
            {modeLabel && <span className={mode === 'ai' ? 'skye-mode skye-mode-ai' : 'skye-mode'}>{modeLabel}</span>}
          </div>
          <p className="text-xs text-ink-soft mt-0.5">Your team-building assistant</p>
        </div>
        <div className="ml-auto flex items-center gap-1">
          {voice.support.speak && (
            <button className="skye-icon-button" onClick={toggleSpeak} aria-pressed={speakReplies}
                    aria-label={speakReplies ? 'Turn spoken replies off' : 'Read replies aloud'}>
              {speakReplies ? <Volume2 size={20} aria-hidden="true" /> : <VolumeX size={20} aria-hidden="true" />}
            </button>
          )}
          <button className="skye-icon-button" onClick={closeAssistant} aria-label="Close the assistant"><X size={20} aria-hidden="true" /></button>
        </div>
      </header>
      {voice.support.speak && voice.voices.length > 0 && (
        <div className="px-4 pt-2 flex items-center gap-2 text-sm">
          <label htmlFor="skye-speech-voice" className="text-ink-soft">Voice</label>
          <select id="skye-speech-voice" aria-label="Speech voice"
                  value={voice.selectedVoice ? (voice.selectedVoice.voiceURI || `${voice.selectedVoice.name}|${voice.selectedVoice.lang}`) : ''}
                  onChange={(event) => voice.selectVoice(event.target.value)}
                  className="input !min-h-[36px] !py-1 max-w-full">
            {voice.voices.map((option) => (
              <option key={option.voiceURI || `${option.name}|${option.lang}`}
                      value={option.voiceURI || `${option.name}|${option.lang}`}>
                {option.name} ({option.lang})
              </option>
            ))}
          </select>
        </div>
      )}

      <div ref={listRef} className="skye-assistant-messages" aria-live="polite">
        {messages.length === 0 && (
          <div className="skye-welcome">
            <div className="skye-welcome-icon" aria-hidden="true"><Sparkles size={18} /></div>
            <div>
              <p className="font-bold text-brand-900">Hi, I&apos;m SKYE</p>
              <p className="text-sm text-ink-soft mt-1">What would you like help with?</p>
            </div>
            <div className="skye-starters">
              {STARTERS.map((s, index) => (
                <button key={s} className="skye-starter" onClick={() => send(s)}>
                  <span className="skye-starter-number" aria-hidden="true">{index + 1}</span>
                  <span>{s}</span>
                  <ArrowRight size={16} aria-hidden="true" />
                </button>
              ))}
            </div>
            <p className="skye-welcome-note">I suggest and explain. You make the final decision.</p>
          </div>
        )}
        {messages.map((m) => (
          <div key={m.id} className={m.role === 'user' ? 'flex justify-end' : ''}>
            {m.role === 'user' ? (
              <p className="bg-brand-600 text-white rounded-2xl rounded-br-sm px-3 py-2 max-w-[85%] whitespace-pre-wrap">{m.text}</p>
            ) : m.reply ? (
              <div className="bg-paper border border-brand-100 rounded-2xl rounded-bl-sm px-4 py-3"><Reply reply={m.reply} /></div>
            ) : m.error ? (
              <p role="alert" className="bg-red-50 border border-red-200 text-red-900 rounded-2xl px-3 py-2 text-sm">{m.error}</p>
            ) : (
              <div className="bg-paper border border-brand-100 rounded-2xl px-4 py-3 text-sm text-ink-soft" role="status">
                <span className="inline-flex items-center gap-2"><Loader2 className="animate-spin" size={16} aria-hidden="true" />{m.status}</span>
                {m.draft && <p className="mt-1 whitespace-pre-wrap opacity-70">{m.draft}</p>}
              </div>
            )}
          </div>
        ))}
      </div>

      {needPrivacy && (
        <div className="mx-4 mb-2 rounded-xl border border-brand-200 bg-brand-50 p-3 text-sm" role="region" aria-label="Voice privacy notice">
          <p className="font-medium flex items-center gap-1"><ShieldCheck size={16} aria-hidden="true" />Before you use your voice</p>
          <ul className="list-disc pl-5 mt-1 space-y-0.5">
            <li>Speech is turned into text by your browser. In Chrome and Edge the audio is sent to the browser company&apos;s speech service. ACE TeamUp does not store your voice.</li>
            <li>The recognized text goes to the same assistant as typed messages. Speech recognition uses English (India); spoken replies use your selected browser voice when available.</li>
            <li>This is speech-to-text, then the assistant, then text-to-speech. It is not a native speech-to-speech model.</li>
            <li>The mic stays on while you speak, even through pauses. Select Done to submit, or select the mic to cancel. It is off while the assistant speaks.</li>
          </ul>
          <div className="mt-2 flex gap-2">
            <button className="btn-primary btn-sm" onClick={acceptPrivacy}>I understand</button>
            <button className="btn-secondary btn-sm" onClick={() => setNeedPrivacy(false)}>Not now</button>
          </div>
        </div>
      )}
      {voiceNote && <p role="alert" className="mx-4 mb-1 text-sm text-red-800">{voiceNote}</p>}
      {voice.listening && (
        <div className="mx-4 mb-1 text-sm text-brand-800" role="status">
          <p>Listening… pause as needed, then select Done to submit. Select the mic to cancel.</p>
          {voice.transcript && <p className="mt-1 whitespace-pre-wrap text-ink-soft">{voice.transcript}</p>}
        </div>
      )}
      {voice.speaking && (
        <div className="mx-4 mb-1 flex items-center gap-2 text-sm text-brand-800" role="status">
          Speaking (the mic is off)…
          <button className="btn-secondary btn-sm ml-auto" onClick={voice.stopSpeaking}><Square size={14} aria-hidden="true" />Stop</button>
        </div>
      )}

      <form className="skye-assistant-composer" onSubmit={(e) => { e.preventDefault(); send(input) }}>
        {voice.support.listen && (
          <button type="button" className={`skye-mic-button ${voice.listening ? 'is-listening' : ''}`}
                  disabled={busy || voice.speaking || (!voice.listening && !!input.trim())}
                  onClick={toggleListening}
                  aria-label={voice.listening ? 'Cancel voice input' : 'Start voice input'}
                  aria-pressed={voice.listening} title={voice.listening ? 'Cancel voice input' : 'Start voice input (English)'}>
            <Mic size={20} aria-hidden="true" />
          </button>
        )}
        {voice.listening && (
          <button type="button" className="btn-primary !px-3" onClick={voice.finishListening}>
            <Check size={16} aria-hidden="true" />Done
          </button>
        )}
        <label className="flex-1">
          <span className="sr-only">Ask the assistant</span>
          <input ref={inputRef} className="input !min-h-[52px] !py-3" value={input} disabled={voice.listening} onChange={(e) => {
            setInput(e.target.value)
            setVoiceNote('')
          }}
                 placeholder={voice.support.listen ? `Type or start voice input (max ${messageLimit.toLocaleString()} characters)` : `Type your question (max ${messageLimit.toLocaleString()} characters)`} />
        </label>
        {busy ? (
          <button type="button" className="btn-secondary !px-3" onClick={stopAll} aria-label="Stop"><Square size={18} aria-hidden="true" /></button>
        ) : (
          <button type="submit" className="skye-send-button" disabled={!input.trim() || voice.listening} aria-label="Send"><Send size={18} aria-hidden="true" /></button>
        )}
      </form>
      {input.length > 0 && (
        <p className="px-4 pb-1 text-right text-xs text-ink-soft" aria-live="polite">
          {input.length.toLocaleString()} / {messageLimit.toLocaleString()} characters
        </p>
      )}
      {!voice.support.listen && (
        <p className="px-4 pb-2 text-xs text-ink-soft">Voice input is not supported in this browser. Typing works everywhere.</p>
      )}
      <p className="skye-assistant-footnote">
        <ShieldCheck size={12} aria-hidden="true" />Suggestions are based on your profile. You make the decisions.
      </p>
    </div>
  )
}
