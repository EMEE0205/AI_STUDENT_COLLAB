import { describe, expect, it } from 'vitest'
import { computeCompleteness, emptyForm, toRequestBody } from '../pages/ProfileForm'

describe('profile completeness (same rules as the backend)', () => {
  it('starts low and reaches 100 when everything is filled', () => {
    const form = emptyForm(null)
    expect(computeCompleteness(form).percent).toBe(15) // availability: 6 hours chosen by default
    Object.assign(form, { name: 'A', college: 'B', bio: 'hi', interests: ['ai'], preferred_role_ids: [2], projects_count: 1, weekends: true })
    form.skills = { 3: { level: 'advanced', proof_link: 'https://github.com/x/y' } }
    const c = computeCompleteness(form)
    expect(c.percent).toBe(100)
    expect(c.missing).toEqual([])
  })

  it('lists what is missing', () => {
    const form = emptyForm(null)
    Object.assign(form, { name: 'A', college: 'B' })
    expect(computeCompleteness(form).missing).toContain('At least one skill')
  })
})

describe('toRequestBody', () => {
  it('builds the payload the backend expects', () => {
    const form = emptyForm(null)
    Object.assign(form, { name: ' Priya ', college: ' B ', phone: '', weekends: true, hours_per_week: '8', interests: ['ai'], preferred_role_ids: [2] })
    form.skills = { 3: { level: 'advanced', proof_link: '' }, 4: { level: 'beginner', proof_link: ' https://x.io ' } }
    const body = toRequestBody(form)
    expect(body).toMatchObject({ name: 'Priya', college: 'B', phone: null, hours_per_week: 8, weekends: true, weekdays: false })
    expect(body.skills).toEqual([
      { skill_id: 3, level: 'advanced', proof_link: null },
      { skill_id: 4, level: 'beginner', proof_link: 'https://x.io' },
    ])
  })
})
