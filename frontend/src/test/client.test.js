import { describe, expect, it } from 'vitest'
import { api, ApiError, configureApi, messageFromDetail } from '../api/client'
import { mockApi } from './mockApi'

describe('messageFromDetail', () => {
  it('uses a plain string', () => expect(messageFromDetail('Team is full', 'x')).toBe('Team is full'))
  it('joins validation problems and hides the "body" prefix', () => {
    const detail = [{ loc: ['body', 'skills'], msg: 'Value error, Each skill can only be listed once' }]
    expect(messageFromDetail(detail, 'x')).toBe('skills: Each skill can only be listed once')
  })
  it('falls back when there is nothing useful', () => expect(messageFromDetail(undefined, 'fallback')).toBe('fallback'))
})

describe('api()', () => {
  it('sends the identity headers and parses JSON', async () => {
    configureApi({ headers: async () => ({ 'X-User-Id': 'abc' }) })
    const calls = mockApi([['GET', /\/api\/students\/me$/, { name: 'Arjun' }]])
    expect(await api('/api/students/me')).toEqual({ name: 'Arjun' })
    expect(calls[0].headers['X-User-Id']).toBe('abc')
  })

  it('turns an error response into an ApiError with the server message', async () => {
    mockApi([['POST', /\/api\/invitations$/, [429, { detail: 'Daily limit reached (3 invitations per day). Try again tomorrow.' }]]])
    await expect(api('/api/invitations', { method: 'POST', body: {} })).rejects.toMatchObject({ status: 429, message: expect.stringContaining('Daily limit') })
  })

  it('returns null for 204', async () => {
    mockApi([['DELETE', /tasks/, [204, null]]])
    expect(await api('/api/teams/1/tasks/2', { method: 'DELETE' })).toBeNull()
  })

  it('reports an unreachable server in plain words', async () => {
    globalThis.fetch = async () => { throw new TypeError('Failed to fetch') }
    const err = await api('/health').catch((e) => e)
    expect(err).toBeInstanceOf(ApiError)
    expect(err.message).toMatch(/Cannot reach the server/)
  })

  it('calls the unauthorized handler on 401', async () => {
    let called = false
    configureApi({ unauthorized: () => { called = true } })
    mockApi([['GET', /me$/, [401, { detail: 'Invalid or expired token' }]]])
    await api('/api/students/me').catch(() => {})
    expect(called).toBe(true)
  })

  it('leaves out empty query parameters', async () => {
    const calls = mockApi([['GET', /students$/, { results: [] }]])
    await api('/api/students', { params: { q: '', role_id: 3, college: undefined } })
    expect(calls[0].search).toBe('?role_id=3')
  })
})
