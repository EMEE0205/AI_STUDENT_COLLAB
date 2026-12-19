import { TextEncoder } from 'node:util'
import { webcrypto } from 'node:crypto'
import { afterAll, beforeAll, describe, expect, it, vi } from 'vitest'
import { emailId } from '../auth/emailId'

beforeAll(() => {
  vi.stubGlobal('crypto', webcrypto)
  vi.stubGlobal('TextEncoder', TextEncoder)
})

afterAll(() => {
  vi.unstubAllGlobals()
})

describe('emailId', () => {
  it('returns the same id for the same e-mail', async () => {
    expect(await emailId('student@example.com')).toBe(await emailId('student@example.com'))
  })

  it('returns different ids for different e-mails', async () => {
    expect(await emailId('one@example.com')).not.toBe(await emailId('two@example.com'))
  })

  it('returns a formatted UUID with version and variant bits set', async () => {
    expect(await emailId('student@example.com')).toMatch(
      /^[0-9a-f]{8}-[0-9a-f]{4}-8[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/,
    )
  })

  it('normalizes e-mail case before hashing', async () => {
    expect(await emailId('Student@Example.com')).toBe(await emailId('student@example.com'))
  })

  it('reports when secure Web Crypto is unavailable', async () => {
    vi.stubGlobal('crypto', {})
    await expect(emailId('student@example.com')).rejects.toThrow(/Secure Web Crypto is unavailable/)
    vi.stubGlobal('crypto', webcrypto)
  })
})
