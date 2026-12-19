// Live contract test: runs the frontend's real API functions against a running backend.
// Skipped unless LIVE_API=1.
//   1. start the backend with AUTH_MODE=dev on a FRESH sample database
//   2. LIVE_API=1 VITE_API_URL=http://localhost:8000 npx vitest run live
import { describe, expect, it } from 'vitest'
import { ApiError, configureApi } from '../api/client'
import { catalog, events, invitations, matching, notifications, safety, students, teams } from '../api/endpoints'

const id = (n) => `00000000-0000-0000-0000-${String(n).padStart(12, '0')}`
const ARJUN = id(1), VIKRAM = id(9), DIVYA = id(6), LAKSHMI = id(12)

let current = { id: ARJUN }
configureApi({ headers: async () => ({ 'X-User-Id': current.id, ...(current.email ? { 'X-User-Email': current.email } : {}) }) })
const as = (who) => { current = typeof who === 'string' ? { id: who } : who }

describe.skipIf(!process.env.LIVE_API)('frontend API layer against the real backend', () => {
  it('works through the whole teammate-finding journey', async () => {
    // profile and catalog
    as(ARJUN)
    const me = await students.me()
    expect(me.name).toBe('Arjun Kumar')
    expect(me.completeness.percent).toBeGreaterThan(0)
    const roles = await catalog.roles()
    const role = (name) => roles.find((r) => r.name === name).id
    expect(roles).toHaveLength(6)
    expect((await catalog.levels()).map((l) => l.level)).toEqual(['beginner', 'intermediate', 'advanced'])
    const evs = await events.list()
    expect(evs[0].sample_data_label).toBeTruthy()

    // the team and the matching call exactly as the pages make them
    const mine = await teams.mine()
    const teamId = mine[0].team.id
    expect(mine[0].skill_gap_summary).toMatch(/Missing/)
    const result = await matching.run({ event_id: evs[0].id, needed_role_ids: [role('Backend'), role('Presenter')], team_id: teamId, priority: 'balanced', limit: 20 })
    const names = result.results.map((r) => r.name)
    expect(names).toContain('Divya Menon')
    expect(names).not.toContain('Ravi Teja') // hidden profile
    for (const r of result.results) {
      expect(r.reasons.length).toBeGreaterThan(0)
      expect(Object.keys(r.breakdown)).toEqual(['skill', 'gap', 'role', 'availability', 'interest', 'experience'])
      expect(typeof r.assigned_role).toBe('string')
      expect(r).toHaveProperty('already_invited')
      expect(r).toHaveProperty('sample_data_label')
    }
    expect(Object.keys(result.grouped_by_role)).toEqual(['Backend', 'Presenter'])
    expect(result.funnel.returned).toBe(result.results.length)

    // browse
    const browse = await students.browse({ q: 'div', limit: 30 })
    expect(browse.results.map((s) => s.name)).toContain('Divya Menon')

    // skill percentage with its calculation
    const fit = await matching.skillMatch({ student_ids: [ARJUN, DIVYA], event_id: evs[0].id, role_ids: [role('Backend')] })
    expect(fit.per_student[0].calculation).toMatch(/=/)
    expect(fit.group.team_coverage_percent).toBeGreaterThan(0)

    // invite, answer as the invited student, team updates
    const sent = await invitations.send({ kind: 'invite', team_id: teamId, receiver_id: VIKRAM, role_id: role('Presenter'), message: 'Join us as presenter' })
    expect(sent.status).toBe('pending')
    as(VIKRAM)
    const inbox = await invitations.list('inbox', 'pending')
    expect(inbox).toHaveLength(1)
    expect(inbox[0]).toMatchObject({ sender_name: 'Arjun Kumar', kind: 'invite', message: 'Join us as presenter' })
    expect((await notifications.list({ unread_only: true, limit: 1 })).unread_count).toBe(1)
    expect(await invitations.respond(inbox[0].id, true)).toMatchObject({ status: 'accepted' })
    const detail = await teams.get(teamId)
    expect(detail.members).toHaveLength(4)
    expect(detail.skill_gap.missing_roles).not.toContain('Presenter')

    // workspace
    const task = await teams.addTask(teamId, { title: 'Write the README', owner_id: VIKRAM })
    expect((await teams.updateTask(teamId, task.id, { status: 'done' })).status).toBe('done')
    await expect(teams.addLink(teamId, { label: 'Bad', url: 'github.com/x' })).rejects.toBeInstanceOf(ApiError)
    await teams.addLink(teamId, { label: 'GitHub', url: 'https://github.com/x/y' })
    const after = await teams.get(teamId)
    expect(after.tasks[0].status).toBe('done')
    expect(after.links.map((l) => l.label)).toContain('GitHub')   // plus the 2 sample links from the seed
    await teams.deleteTask(teamId, task.id)

    // the daily limit message reaches the UI as readable text (the test server allows 2 per day)
    as(ARJUN)
    await invitations.send({ kind: 'invite', team_id: teamId, receiver_id: DIVYA, message: 'Backend please' })
    await expect(invitations.send({ kind: 'invite', team_id: teamId, receiver_id: id(15), message: 'And you?' }))
      .rejects.toMatchObject({ status: 429, message: expect.stringMatching(/Daily limit reached/) })
  })

  it('creates a new profile with a personal e-mail when any-email sign-up is enabled', async () => {
    const newId = crypto.randomUUID()
    const body = { name: `Live Gmail ${newId.slice(0, 8)}`, college: 'Test College', weekends: true, hours_per_week: 5, skills: [], preferred_role_ids: [], interests: ['ai'] }
    as({ id: newId, email: `live-${newId.slice(0, 8)}@gmail.com` })
    const created = await students.create(body)
    expect(created.verified).toBe(true)
    const browse = await students.browse({ q: body.name, limit: 30 })
    expect(browse.results.map((student) => student.id)).toContain(created.id)
    await expect(students.create(body)).rejects.toMatchObject({ status: 409 })
    // a validation problem comes back as readable text
    await expect(students.update({ ...body, skills: [{ skill_id: 1, level: 'advanced' }, { skill_id: 1, level: 'beginner' }] }))
      .rejects.toMatchObject({ status: 422, message: expect.stringMatching(/only be listed once/) })
  })

  it('blocking hides a student, and the not-found reasoning arrives intact', async () => {
    as(ARJUN)
    const roles = await catalog.roles()
    const researcher = roles.find((r) => r.name === 'Researcher').id
    const evs = await events.list()
    await safety.block(LAKSHMI)
    const found = await matching.run({ event_id: evs[0].id, needed_role_ids: [researcher], priority: 'weekend_availability', limit: 10 })
    expect(found.results.map((r) => r.name)).not.toContain('Lakshmi Rao')
    expect(found.not_found).toBeTruthy()
    expect(found.not_found.searched.roles).toEqual(['Researcher'])
    expect(found.not_found.reasons.length).toBeGreaterThan(0)
    expect(found.not_found.next_steps.length).toBeGreaterThan(0)
    expect(JSON.stringify(found.not_found)).not.toContain('Lakshmi')
    await expect(students.get(LAKSHMI)).rejects.toMatchObject({ status: 404 })
  })
})
