// Calls to the assistant endpoints. The Gemini key never reaches the browser: only our backend talks to Gemini.
import { API_URL, ApiError, api, authHeaders, messageFromDetail } from '../api/client'

export const agent = {
  status: () => api('/api/agent/status'),
  confirm: (id) => api(`/api/agent/actions/${id}/confirm`, { method: 'POST' }),
  cancel: (id) => api(`/api/agent/actions/${id}/cancel`, { method: 'POST' }),
  undo: (id) => api(`/api/agent/actions/${id}/undo`, { method: 'POST' }),
}

/** Parse a server-sent-events text buffer. Returns the finished events and the unfinished rest. */
export function parseSse(buffer) {
  const events = []
  const parts = buffer.split('\n\n')
  const rest = parts.pop()
  for (const block of parts) {
    const dataLine = block.split('\n').find((l) => l.startsWith('data: '))
    if (!dataLine) continue
    try {
      events.push(JSON.parse(dataLine.slice(6)))
    } catch {
      /* ignore a broken block */
    }
  }
  return { events, rest }
}

/**
 * Ask the assistant and stream progress. `onEvent` gets: status, tool_start, tool_done, token, final, error.
 * Resolves with the final reply. Pass an AbortSignal to stop.
 */
export async function streamChat({ message, history, context, voice }, onEvent, signal) {
  let response
  try {
    response = await fetch(`${API_URL}/api/agent/chat/stream`, {
      method: 'POST',
      signal,
      headers: { Accept: 'text/event-stream', 'Content-Type': 'application/json', ...(await authHeaders()) },
      body: JSON.stringify({ message, history, context, voice: !!voice }),
    })
  } catch (err) {
    if (err?.name === 'AbortError') throw err
    throw new ApiError(0, 'Cannot reach the server. Check that the backend is running and try again.')
  }
  if (!response.ok) {
    let detail = null
    try {
      detail = (await response.json())?.detail
    } catch {
      /* not JSON */
    }
    throw new ApiError(response.status, messageFromDetail(detail, `Something went wrong (error ${response.status}).`), detail)
  }
  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  let reply = null
  for (;;) {
    const { value, done } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    const { events, rest } = parseSse(buffer)
    buffer = rest
    for (const ev of events) {
      onEvent?.(ev)
      if (ev.type === 'final') reply = ev.reply
      if (ev.type === 'error') throw new ApiError(500, ev.message || 'The assistant hit a problem.')
    }
  }
  if (!reply) throw new ApiError(500, 'The assistant did not finish its answer. Please try again.')
  return reply
}
