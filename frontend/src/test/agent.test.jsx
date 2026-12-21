import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { act, fireEvent, render, renderHook, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import AgentPanel from '../components/AgentPanel'
import { parseSse, streamChat } from '../agent/agentApi'
import { useVoice } from '../agent/useVoice'

const REPLY = {
  mode: 'ai', fallback_reason: null,
  result: 'Divya Menon is your best Backend match with 93.3 out of 100.',
  reasoning: 'Strong backend skills fill your missing gap.',
  data_used: ['4 ranked candidates for the hackathon. Read 2026-12-16 10:00:00 UTC'],
  caveat: ['Profile data is self-declared, so treat scores as a guide, not a guarantee.'],
  ui_actions: [], pending_actions: [], tools: [], verification: { numbers_checked: 1, not_traced: [] },
  steps: 2, spoken_summary: 'Divya Menon is your best Backend match. Full details are on your screen.', text: 'x',
}

function sse(events, { split = false } = {}) {
  const text = events.map((e) => `event: ${e.type}\ndata: ${JSON.stringify(e)}\n\n`).join('')
  const enc = new TextEncoder()
  const chunks = split ? [text.slice(0, 25), text.slice(25)] : [text]
  return new Response(new ReadableStream({
    start(c) { chunks.forEach((ch) => c.enqueue(enc.encode(ch))); c.close() },
  }), { status: 200, headers: { 'Content-Type': 'text/event-stream' } })
}

function json(body, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

function mockFetch(handlers) {
  const calls = []
  globalThis.fetch = vi.fn(async (url, init = {}) => {
    const path = new URL(url).pathname
    calls.push({ path, method: init.method || 'GET', body: init.body ? JSON.parse(init.body) : undefined })
    for (const [pattern, respond] of handlers) if (pattern.test(path)) return respond({ path, init })
    return json({ detail: 'no mock' }, 404)
  })
  return calls
}

function Where() {
  return <p data-testid="where">{useLocation().pathname}</p>
}
function renderPanel(path = '/') {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes><Route path="*" element={<><AgentPanel /><Where /></>} /></Routes>
    </MemoryRouter>,
  )
}

async function openAssistant() {
  await userEvent.click(screen.getByRole('button', { name: /ask ai|open the assistant/i }))
}

describe('SSE parsing', () => {
  it('keeps an unfinished event for the next chunk', () => {
    const a = parseSse('event: token\ndata: {"type":"token","text":"Hi"}\n\nevent: fin')
    expect(a.events).toEqual([{ type: 'token', text: 'Hi' }])
    const b = parseSse(`${a.rest}al\ndata: {"type":"final"}\n\n`)
    expect(b.events).toEqual([{ type: 'final' }])
  })

  it('streams events and returns the final reply, even when chunks split an event', async () => {
    mockFetch([[/chat\/stream$/, () => sse([{ type: 'status', text: 'Thinking…' }, { type: 'token', text: 'Hel' },
      { type: 'final', reply: REPLY }], { split: true })]])
    const seen = []
    const reply = await streamChat({ message: 'hi', history: [], context: {}, voice: false }, (e) => seen.push(e.type))
    expect(seen).toEqual(['status', 'token', 'final'])
    expect(reply.result).toMatch(/Divya/)
  })

  it('turns a 429 into a readable message', async () => {
    mockFetch([[/chat\/stream$/, () => json({ detail: 'You are sending messages very fast.' }, 429)]])
    await expect(streamChat({ message: 'hi', history: [] })).rejects.toThrow(/very fast/)
  })
})

describe('Assistant panel', () => {
  beforeEach(() => {
    window.HTMLElement.prototype.scrollTo = vi.fn()
    localStorage.removeItem('aceteamup.skyeMinimised')
    localStorage.removeItem('aceteamup.voicePrivacyOk')
    localStorage.removeItem('aceteamup.speakReplies')
    localStorage.removeItem('aceteamup.skyeVoice')
  })

  it('shows Result, Reasoning, Data used and Caveat, and sends the page the student is on', async () => {
    const calls = mockFetch([
      [/agent\/status$/, () => json({ mode: 'ai' })],
      [/chat\/stream$/, () => sse([{ type: 'tool_start', name: 'find_teammates', label: 'Searching teammates' },
        { type: 'final', reply: REPLY }])],
    ])
    renderPanel('/teams/10000000-0000-0000-0000-000000000001')
    await openAssistant()
    expect(await screen.findByText('AI')).toBeInTheDocument()
    await userEvent.type(screen.getByLabelText(/ask the assistant/i), 'best backend teammate?')
    await userEvent.click(screen.getByRole('button', { name: 'Send' }))
    expect(await screen.findByText(REPLY.result)).toBeInTheDocument()
    expect(screen.queryByText(REPLY.reasoning)).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'More information' }))
    expect(await screen.findByText(REPLY.reasoning)).toBeInTheDocument()
    expect(screen.getByText('What SKYE used')).toBeInTheDocument()
    expect(screen.getByText(REPLY.data_used[0])).toBeInTheDocument()
    expect(screen.getByText(REPLY.caveat[0])).toBeInTheDocument()
    expect(screen.getByText(/93.3 out of 100/)).toBeInTheDocument()
    const sent = calls.find((c) => c.path.endsWith('/chat/stream')).body
    expect(sent.context.team_id).toBe('10000000-0000-0000-0000-000000000001')
    expect(sent.voice).toBe(false)
  })

  it('opens a page at once when the assistant asks for it (read-like action)', async () => {
    mockFetch([[/agent\/status$/, () => json({ mode: 'ai' })],
      [/chat\/stream$/, () => sse([{ type: 'final', reply: { ...REPLY, ui_actions: [{ type: 'navigate', path: '/invitations', label: 'Open Invitations' }] } }])]])
    renderPanel('/')
    await openAssistant()
    await userEvent.click(screen.getByRole('button', { name: 'Open my invitations' }))
    await waitFor(() => expect(screen.getByTestId('where')).toHaveTextContent('/invitations'))
  })

  it('a change waits for Confirm: nothing is sent until the button is pressed, then Undo is offered', async () => {
    const action = { action_id: 'tok1', action: 'send_invitation', summary: 'Send an invitation to Divya Menon to join Team A',
      details: ['To: Divya Menon', 'Message: “Hi”'], undoable: true, undo_note: 'Undo withdraws the invitation.', state: 'pending', expires_in: 300 }
    const calls = mockFetch([[/agent\/status$/, () => json({ mode: 'ai' })],
      [/chat\/stream$/, () => sse([{ type: 'final', reply: { ...REPLY, pending_actions: [action] } }])],
      [/actions\/tok1\/confirm$/, () => json({ state: 'done', message: 'Invitation sent to Divya Menon.', undoable: true, undo_expires_in: 600 })],
      [/actions\/tok1\/undo$/, () => json({ state: 'undone', message: 'Invitation withdrawn.' })]])
    renderPanel('/')
    await openAssistant()
    await userEvent.type(screen.getByLabelText(/ask the assistant/i), 'invite Divya')
    await userEvent.click(screen.getByRole('button', { name: 'Send' }))
    const card = await screen.findByRole('region', { name: /waiting for your confirmation/i })
    expect(within(card).getByText(/Please confirm/i)).toBeInTheDocument()
    expect(calls.some((c) => c.path.includes('/actions/'))).toBe(false)
    await userEvent.click(within(card).getByRole('button', { name: /confirm/i }))
    expect(await within(card).findByText('Invitation sent to Divya Menon.')).toBeInTheDocument()
    await userEvent.click(within(card).getByRole('button', { name: /undo/i }))
    expect(await within(card).findByText('Invitation withdrawn.')).toBeInTheDocument()
    expect(calls.filter((c) => c.path.includes('/actions/')).map((c) => c.path.split('/').pop())).toEqual(['confirm', 'undo'])
  })

  it('Cancel sends the cancel request and changes nothing', async () => {
    const action = { action_id: 'tok2', action: 'block_student', summary: 'Block Imran', details: [], undoable: true, undo_note: '', state: 'pending' }
    const calls = mockFetch([[/agent\/status$/, () => json({ mode: 'ai' })],
      [/chat\/stream$/, () => sse([{ type: 'final', reply: { ...REPLY, pending_actions: [action] } }])],
      [/actions\/tok2\/cancel$/, () => json({ state: 'cancelled', message: 'Cancelled. Nothing was changed.' })]])
    renderPanel('/')
    await openAssistant()
    await userEvent.type(screen.getByLabelText(/ask the assistant/i), 'block Imran')
    await userEvent.click(screen.getByRole('button', { name: 'Send' }))
    await userEvent.click(await screen.findByRole('button', { name: /^cancel$/i }))
    expect(await screen.findByText(/Nothing was changed/)).toBeInTheDocument()
    expect(calls.some((c) => c.path.endsWith('/confirm'))).toBe(false)
  })

  it('shows a Basic mode label when the AI is not available', async () => {
    mockFetch([[/agent\/status$/, () => json({ mode: 'rule_based' })],
      [/chat\/stream$/, () => sse([{ type: 'final', reply: { ...REPLY, mode: 'rule_based' } }])]])
    renderPanel('/')
    await openAssistant()
    expect(await screen.findAllByText('Basic mode')).not.toHaveLength(0)
  })

  it('sends a long question intact within the shared 4,000 character limit', async () => {
    const calls = mockFetch([[/agent\/status$/, () => json({ mode: 'ai', limits: { message_chars: 1600 } })],
      [/chat\/stream$/, () => sse([{ type: 'final', reply: REPLY }])]])
    renderPanel('/')
    await openAssistant()
    const longQuestion = `Explain the matching process.${' Please include context.'.repeat(60)}`
    const input = screen.getByLabelText(/ask the assistant/i)
    await waitFor(() => expect(input.placeholder).toContain('1,600 characters'))
    fireEvent.change(input, { target: { value: longQuestion } })
    expect(screen.getByText(`${longQuestion.length.toLocaleString()} / 1,600 characters`)).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Send' }))

    expect(await screen.findByText(REPLY.result)).toBeInTheDocument()
    expect(calls.find((call) => call.path.endsWith('/chat/stream')).body.message).toBe(longQuestion)
  })

  it('does not silently truncate over-limit questions', async () => {
    const calls = mockFetch([[/agent\/status$/, () => json({ mode: 'ai', limits: { message_chars: 1200 } })]])
    renderPanel('/')
    await openAssistant()
    const input = screen.getByLabelText(/ask the assistant/i)
    const longQuestion = 'x'.repeat(1201)
    fireEvent.change(input, { target: { value: longQuestion } })

    expect(input).toHaveValue(longQuestion)
    expect(screen.getByText('1,201 / 1,200 characters')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Send' }))
    expect(await screen.findByRole('alert')).toHaveTextContent(/must be 1,200 characters or fewer/i)
    expect(calls.some((call) => call.path.endsWith('/chat/stream'))).toBe(false)
  })

  it('has no mic when the browser cannot listen, and says typing works', async () => {
    mockFetch([[/agent\/status$/, () => json({ mode: 'ai' })]])
    renderPanel('/')
    await openAssistant()
    expect(screen.queryByRole('button', { name: /hold to talk/i })).not.toBeInTheDocument()
    expect(screen.getByText(/Voice input is not supported/)).toBeInTheDocument()
  })
})

describe('Voice (chained: speech-to-text, assistant, text-to-speech)', () => {
  let recognitions
  let utterance
  beforeEach(() => {
    recognitions = []
    utterance = null
    window.SpeechRecognition = class {
      constructor() { recognitions.push(this); this.started = false; this.aborted = false }
      start() { this.started = true }
      stop() { this.stopped = true; this.onend?.() }
      abort() { this.aborted = true; this.onend?.() }
    }
    window.SpeechSynthesisUtterance = class { constructor(text) { this.text = text } }
    window.speechSynthesis = {
      speak: vi.fn((u) => { utterance = u }),
      cancel: vi.fn(),
      getVoices: vi.fn(() => [
        { name: 'System English', lang: 'en-US', voiceURI: 'english-system' },
        { name: 'Warm Natural English', lang: 'en-IN', voiceURI: 'warm-natural' },
      ]),
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    }
  })
  afterEach(() => {
    delete window.SpeechRecognition
    delete window.SpeechSynthesisUtterance
    delete window.speechSynthesis
  })

  it('keeps listening through pauses and joins final transcript segments only after Done', async () => {
    const onTranscript = vi.fn()
    const { result } = renderHook(() => useVoice({ onTranscript }))
    act(() => { result.current.startListening() })
    const first = recognitions[0]
    expect(first.started).toBe(true)
    expect(first.continuous).toBe(true)
    expect(first.interimResults).toBe(true)
    expect(result.current.listening).toBe(true)
    act(() => {
      first.onresult({
        resultIndex: 0,
        results: [Object.assign([{ transcript: 'Explain Smart Campus' }], { isFinal: true })],
      })
      first.onerror({ error: 'no-speech' })
      first.onend()
    })
    expect(onTranscript).not.toHaveBeenCalled()
    expect(result.current.listening).toBe(true)
    expect(result.current.transcript).toContain('Explain Smart Campus')
    await act(async () => new Promise((resolve) => setTimeout(resolve, 180)))
    const second = recognitions[1]
    expect(second.started).toBe(true)
    act(() => {
      second.onresult({
        resultIndex: 0,
        results: [Object.assign([{ transcript: 'and find me a backend teammate' }], { isFinal: true })],
      })
      result.current.finishListening()
    })
    expect(onTranscript).toHaveBeenCalledWith('Explain Smart Campus and find me a backend teammate')
    expect(result.current.listening).toBe(false)
  })

  it('does not submit a partial transcript after cancellation', () => {
    const onTranscript = vi.fn()
    const { result } = renderHook(() => useVoice({ onTranscript }))
    act(() => { result.current.startListening() })
    const rec = recognitions[0]
    act(() => {
      rec.onresult({
        resultIndex: 0,
        results: [Object.assign([{ transcript: 'partial question' }], { isFinal: false })],
      })
      result.current.cancelListening()
    })
    expect(rec.aborted).toBe(true)
    expect(onTranscript).not.toHaveBeenCalled()
    expect(result.current.listening).toBe(false)
    expect(result.current.transcript).toBe('')
  })

  it('the mic is switched off while speaking, cannot start until the voice ends, and Stop works', () => {
    const { result } = renderHook(() => useVoice({}))
    act(() => { result.current.startListening() })
    const first = recognitions[0]
    act(() => { result.current.speak('Short summary.') })
    expect(first.aborted).toBe(true)                          // listening was cut when the voice started
    expect(result.current.speaking).toBe(true)
    expect(window.speechSynthesis.speak).toHaveBeenCalledTimes(1)
    expect(utterance.lang).toBe('en-IN')
    let started = false
    act(() => { started = result.current.startListening() })
    expect(started).toBe(false)                               // no listening while the assistant speaks
    act(() => { result.current.stopSpeaking() })
    expect(window.speechSynthesis.cancel).toHaveBeenCalled()
    expect(result.current.speaking).toBe(false)
    act(() => { started = result.current.startListening() })
    expect(started).toBe(true)
  })

  it('offers installed voices with a warm default that can be changed', async () => {
    mockFetch([[/agent\/status$/, () => json({ mode: 'ai' })]])
    renderPanel('/')
    await openAssistant()
    const selector = await screen.findByRole('combobox', { name: 'Speech voice' })
    expect(selector).toHaveValue('warm-natural')
    expect(within(selector).getByRole('option', { name: 'Warm Natural English (en-IN)' })).toBeInTheDocument()
    await userEvent.selectOptions(selector, 'english-system')
    expect(selector).toHaveValue('english-system')
  })

  it('the first voice click shows the privacy notice, then starts listening only after consent', async () => {
    mockFetch([[/agent\/status$/, () => json({ mode: 'ai' })]])
    renderPanel('/')
    await openAssistant()
    await userEvent.click(screen.getByRole('button', { name: 'Start voice input' }))
    expect(await screen.findByRole('region', { name: /voice privacy notice/i })).toBeInTheDocument()
    expect(recognitions).toHaveLength(0)
    expect(screen.getByText(/not a native speech-to-speech model/i)).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /i understand/i }))
    await userEvent.click(screen.getByRole('button', { name: 'Start voice input' }))
    expect(recognitions[0].started).toBe(true)
  })

  it('sends the final spoken question only after Done and reads the short answer aloud', async () => {
    localStorage.setItem('aceteamup.voicePrivacyOk', '1')
    const calls = mockFetch([[/agent\/status$/, () => json({ mode: 'ai' })],
      [/chat\/stream$/, () => sse([{ type: 'final', reply: REPLY }])]])
    renderPanel('/')
    await openAssistant()
    await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Speech voice' }), 'english-system')
    await userEvent.click(screen.getByRole('button', { name: 'Start voice input' }))
    act(() => {
      recognitions[0].onresult({
        resultIndex: 0,
        results: [Object.assign([{ transcript: 'find a backend teammate' }], { isFinal: true })],
      })
    })
    expect(screen.getByText(/find a backend teammate/i)).toBeInTheDocument()
    expect(calls.some((call) => call.path.endsWith('/chat/stream'))).toBe(false)
    await userEvent.click(screen.getByRole('button', { name: 'Done' }))
    await screen.findByText(/93.3 out of 100/)
    expect(calls.find((c) => c.path.endsWith('/chat/stream')).body.voice).toBe(true)
    expect(calls.find((c) => c.path.endsWith('/chat/stream')).body.message).toBe('find a backend teammate')
    await waitFor(() => expect(utterance?.text).toBe(REPLY.spoken_summary))
    expect(screen.getByRole('button', { name: /^stop$/i })).toBeInTheDocument()
    expect(utterance.voice.voiceURI).toBe('english-system')
    expect(utterance.rate).toBe(0.94)
    expect(utterance.pitch).toBe(1.04)
  })

  it('aborts microphone input when the assistant closes without submitting a partial question', async () => {
    localStorage.setItem('aceteamup.voicePrivacyOk', '1')
    const calls = mockFetch([[/agent\/status$/, () => json({ mode: 'ai' })]])
    renderPanel('/')
    await openAssistant()
    await userEvent.click(screen.getByRole('button', { name: 'Start voice input' }))
    const rec = recognitions[0]
    act(() => {
      rec.onresult({
        resultIndex: 0,
        results: [Object.assign([{ transcript: 'unfinished question' }], { isFinal: false })],
      })
    })
    await userEvent.click(screen.getByRole('button', { name: 'Close the assistant' }))
    expect(rec.aborted).toBe(true)
    expect(screen.queryByRole('dialog', { name: 'ACE TeamUp assistant' })).not.toBeInTheDocument()
    expect(calls.some((call) => call.path.endsWith('/chat/stream'))).toBe(false)
  })
})
