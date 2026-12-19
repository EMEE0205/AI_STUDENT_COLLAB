import { describe, expect, it } from 'vitest'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import App from '../App'
import { AuthProvider } from '../auth/AuthContext'
import { CatalogProvider } from '../components/CatalogContext'
import ConnectionAction from '../components/ConnectionAction'
import Recommended from '../pages/Recommended'
import { ScoreRing, bandFor } from '../components/ui'
import TeamSeats from '../components/TeamSeats'
import { ToastProvider } from '../components/Toast'
import { CANDIDATE, MATCH_RESULT, ROLES, TEAM_DETAIL, mockApi } from './mockApi'
import { emailId } from '../auth/emailId'

const matchUrl = '/recommended?event=1&roles=3,5&priority=balanced&team=team-1'

function renderRecommended() {
  return render(
    <MemoryRouter initialEntries={[matchUrl]}>
      <ToastProvider><Recommended /></ToastProvider>
    </MemoryRouter>,
  )
}

describe('Recommended teammates', () => {
  it('shows each recommendation with its reasons, cautions and score table', async () => {
    mockApi([
      ['POST', /\/api\/matching\/run$/, MATCH_RESULT],
      ['GET', /\/api\/teams\/team-1$/, TEAM_DETAIL],
    ])
    renderRecommended()

    const card = await screen.findByRole('article', { name: /Divya Menon, Backend/ })
    expect(within(card).getByText('Verified')).toBeInTheDocument()
    expect(within(card).getByText('Sample data')).toBeInTheDocument()
    expect(within(card).getByText(/Fills your team's missing Backend skills/)).toBeInTheDocument()
    expect(within(card).getByText(/No proof link added/)).toBeInTheDocument()
    expect(within(card).getByText('Strong fit')).toBeInTheDocument()      // band word, not colour alone
    expect(within(card).getByRole('img', { name: /Compatibility 93.3 out of 100/ })).toBeInTheDocument()

    // the calculation is visible: factor, score, weight, points
    expect(within(card).getByText('Skill Gap Fill')).toBeInTheDocument()
    expect(within(card).getByText('Compatibility score').closest('tr')).toHaveTextContent('93.3')
    // the team panel shows who is still needed
    expect(screen.getByText('Missing: Backend, Presenter')).toBeInTheDocument()
    expect(screen.getByText(MATCH_RESULT.disclaimer)).toBeInTheDocument()
  })

  it('sends an invitation with the written message and marks the card', async () => {
    const calls = mockApi([
      ['POST', /\/api\/matching\/run$/, MATCH_RESULT],
      ['GET', /\/api\/teams\/team-1$/, TEAM_DETAIL],
      ['POST', /\/api\/invitations$/, [201, { id: 'inv-1', status: 'pending' }]],
    ])
    renderRecommended()
    await screen.findByRole('article', { name: /Divya Menon/ })
    await userEvent.click(screen.getByRole('button', { name: /Send invite/ }))

    const dialog = await screen.findByRole('dialog', { name: /Invite Divya Menon/ })
    const box = within(dialog).getByLabelText('Your message')
    await userEvent.clear(box)
    await userEvent.type(box, 'Join us as our backend developer')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Send invitation' }))

    await waitFor(() => expect(screen.getByText('Invitation sent')).toBeInTheDocument())
    const sent = calls.find((c) => c.path === '/api/invitations')
    expect(sent.body).toMatchObject({ kind: 'invite', team_id: 'team-1', receiver_id: 'cand-1', message: 'Join us as our backend developer' })
  })

  it('shows the server message when the daily limit is reached', async () => {
    mockApi([
      ['POST', /\/api\/matching\/run$/, MATCH_RESULT],
      ['GET', /\/api\/teams\/team-1$/, TEAM_DETAIL],
      ['POST', /\/api\/invitations$/, [429, { detail: 'Daily limit reached (10 invitations per day). Try again tomorrow.' }]],
    ])
    renderRecommended()
    await screen.findByRole('article', { name: /Divya Menon/ })
    await userEvent.click(screen.getByRole('button', { name: /Send invite/ }))
    const dialog = await screen.findByRole('dialog')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Send invitation' }))
    expect(await screen.findByText(/Daily limit reached/)).toBeInTheDocument()
  })

  it('explains an empty result: what was searched, why, alternatives and next steps', async () => {
    const notFound = {
      ...MATCH_RESULT, results: [], grouped_by_role: { Backend: [], Presenter: [] },
      not_found: {
        searched: { event: 'AI for Healthcare Hackathon (sample event)', roles: ['Presenter'], availability: 'weekends, 10 h/week' },
        reasons: ['12 students are visible for this event, but none share your availability (weekends).'],
        alternatives: [{ idea: 'Relax the availability requirement', detail: '1 student(s) fit the roles but are free on different days.',
          examples: [{ student_id: 's4', name: 'Kiran Raj', college: 'Sample University D', role: 'Presenter', available: ['weekdays'], hours_per_week: 5 }] }],
        next_steps: ['Relax your availability or priority and search again.'],
      },
    }
    mockApi([['POST', /\/api\/matching\/run$/, notFound], ['GET', /\/api\/teams\/team-1$/, TEAM_DETAIL]])
    renderRecommended()
    expect(await screen.findByRole('heading', { name: 'No matches found' })).toBeInTheDocument()
    expect(screen.getByText('What we searched')).toBeInTheDocument()
    expect(screen.getByText(/none share your availability/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Kiran Raj' })).toHaveAttribute('href', '/students/s4')
    expect(screen.getByText('Next steps')).toBeInTheDocument()
  })

  it('offers to create a team when there is none', async () => {
    mockApi([['POST', /\/api\/matching\/run$/, MATCH_RESULT]])
    render(
      <MemoryRouter initialEntries={['/recommended?event=1&roles=3,5&priority=balanced']}>
        <ToastProvider><Recommended /></ToastProvider>
      </MemoryRouter>,
    )
    expect(await screen.findByRole('link', { name: 'Create my team' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Create team to invite/ })).toBeInTheDocument()
  })
})

describe('student connections', () => {
  it('sends an optional note and switches to the sent-request state', async () => {
    const calls = mockApi([['POST', /\/api\/connections$/, [201, { id: 'connection-1' }]]])
    render(
      <MemoryRouter>
        <ToastProvider><ConnectionAction studentId="cand-1" name="Divya Menon" /></ToastProvider>
      </MemoryRouter>,
    )

    await userEvent.click(screen.getByRole('button', { name: 'Connect' }))
    const dialog = await screen.findByRole('dialog', { name: 'Connect with Divya Menon' })
    await userEvent.type(within(dialog).getByLabelText('Note (optional)'), 'Would you like to collaborate?')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Send request' }))

    expect(await screen.findByRole('button', { name: 'Request sent' })).toBeInTheDocument()
    expect(calls.find((call) => call.path === '/api/connections').body).toEqual({
      addressee_id: 'cand-1', message: 'Would you like to collaborate?',
    })
  })
})

describe('character motion', () => {
  it('shows the searching squad while teammates are being found', () => {
    globalThis.fetch = () => new Promise(() => {})      // never answers: stays in the loading state
    renderRecommended()
    const status = screen.getByText(/Finding teammates/).closest('[role="status"]')
    expect(status).toHaveTextContent('Finding teammates')
    expect(status.querySelectorAll('.squad-figure')).toHaveLength(6)   // one character per role
  })

  it('animates every character figure and blinks the eyes (CSS classes the stylesheet animates)', () => {
    render(<TeamSeats members={TEAM_DETAIL.members} neededRoles={TEAM_DETAIL.needed_roles} maxSize={5} />)
    expect(document.querySelectorAll('.squad-figure')).toHaveLength(3)
    expect(document.querySelectorAll('.squad-eyes')).toHaveLength(3)
    expect(document.querySelectorAll('.seat-pulse')).toHaveLength(2)   // the two open seats pulse
  })
})

function renderWorkspace(detail) {
  localStorage.setItem('aceteamup.devUser', JSON.stringify({ id: 'm1' }))
  mockApi([
    ['GET', /\/api\/students\/me$/, { id: 'm1', name: 'Arjun Kumar', skills: [], preferred_roles: [], interests: [], availability: {}, completeness: { percent: 100, missing: [] } }],
    ['GET', /\/api\/catalog\/roles$/, ROLES], ['GET', /\/api\/catalog\/skills$/, []], ['GET', /\/api\/catalog\/levels$/, []],
    ['GET', /\/api\/invitations$/, []], ['GET', /\/api\/notifications$/, { unread_count: 0, notifications: [] }],
    ['GET', /\/api\/teams\/team-1$/, detail],
  ])
  return render(
    <MemoryRouter initialEntries={['/teams/team-1']}>
      <ToastProvider><AuthProvider><CatalogProvider><App /></CatalogProvider></AuthProvider></ToastProvider>
    </MemoryRouter>,
  )
}

describe('team page celebration', () => {
  it('celebrates once the team is full', async () => {
    renderWorkspace({ ...TEAM_DETAIL, team: { ...TEAM_DETAIL.team, status: 'full', slots_filled: 5, slots_open: 0 } })
    expect(await screen.findByText('Your team is full. Time to start building!')).toBeInTheDocument()
    expect(document.querySelectorAll('.confetti-piece').length).toBeGreaterThan(0)
  })

  it('stays calm while seats are still open', async () => {
    renderWorkspace(TEAM_DETAIL)
    expect(await screen.findByRole('heading', { name: 'Members' })).toBeInTheDocument()
    expect(screen.queryByText(/Your team is full/)).not.toBeInTheDocument()
  })
})

describe('small components', () => {
  it('names the fit band in words', () => {
    expect(bandFor(80)).toBe('Strong fit')
    expect(bandFor(60)).toBe('Good fit')
    expect(bandFor(30)).toBe('Possible fit')
    render(<ScoreRing value={61.4} />)
    expect(screen.getByText('Good fit')).toBeInTheDocument()
  })

  it('shows filled seats and the roles a team still needs', () => {
    render(<TeamSeats members={TEAM_DETAIL.members} neededRoles={TEAM_DETAIL.needed_roles} maxSize={5} />)
    expect(screen.getByText('Arjun')).toBeInTheDocument()
    expect(screen.getByText('ML/AI (lead)')).toBeInTheDocument()
    expect(screen.getByText('Backend')).toBeInTheDocument()
    expect(screen.getByText('Presenter')).toBeInTheDocument()
    expect(screen.getAllByText('Needed')).toHaveLength(2)
  })
})

describe('app flow in dev mode', () => {
  it('logs in with an e-mail identity and lands on the dashboard', async () => {
    const email = 'student.demo@gmail.com'
    const id = await emailId(email)
    const profile = {
      id, name: 'Demo Student', college: 'A', skills: [], preferred_roles: [], interests: [],
      availability: { weekdays: false, weekends: true, hours_per_week: 10 }, projects_count: 0, competitions_count: 0,
      completeness: { percent: 55, missing: ['A proof link on at least one skill'] },
    }
    const calls = mockApi([
      ['GET', /\/api\/students\/me$/, profile],
      ['GET', /\/api\/catalog\/roles$/, ROLES],
      ['GET', /\/api\/catalog\/skills$/, []],
      ['GET', /\/api\/catalog\/levels$/, []],
      ['GET', /\/api\/invitations$/, []],
      ['GET', /\/api\/teams\/mine$/, [{ team: { id: 'team-1', event_id: 1 }, skill_gap_summary: 'Missing: Backend, Presenter' }]],
      ['GET', /\/api\/teams\/team-1$/, TEAM_DETAIL],
      ['GET', /\/api\/notifications$/, { unread_count: 2, notifications: [] }],
    ])
    render(
      <MemoryRouter initialEntries={['/']}>
        <ToastProvider><AuthProvider><CatalogProvider><App /></CatalogProvider></AuthProvider></ToastProvider>
      </MemoryRouter>,
    )
    await userEvent.type(screen.getByLabelText('E-mail'), `  ${email.toUpperCase()}  `)
    await userEvent.click(screen.getByRole('button', { name: 'Continue' }))
    expect(await screen.findByRole('heading', { name: /Hi Demo, who is on your team\?/ })).toBeInTheDocument()
    expect(screen.getByText('Missing: Backend, Presenter')).toBeInTheDocument()
    expect(screen.getByText(/2 unread updates/)).toBeInTheDocument()
    const me = calls.find((c) => c.path === '/api/students/me')
    expect(me.headers['X-User-Id']).toBe(id)
    expect(me.headers['X-User-Email']).toBe(email)
  })

  it('sends an e-mail without a profile to onboarding', async () => {
    const email = 'new.student@gmail.com'
    const id = await emailId(email)
    const calls = mockApi([
      ['GET', /\/api\/students\/me$/, [404, { detail: 'Profile not created yet.' }]],
      ['GET', /\/api\/catalog\/roles$/, ROLES],
      ['GET', /\/api\/catalog\/skills$/, [{ id: 1, name: 'React', role_id: 2, role: 'Frontend', is_core: true }]],
      ['GET', /\/api\/catalog\/levels$/, [{ level: 'beginner', meaning: 'Completed a tutorial', value: 0.4 }]],
    ])
    render(
      <MemoryRouter initialEntries={['/']}>
        <ToastProvider><AuthProvider><CatalogProvider><App /></CatalogProvider></AuthProvider></ToastProvider>
      </MemoryRouter>,
    )
    await userEvent.type(screen.getByLabelText('E-mail'), email)
    await userEvent.click(screen.getByRole('button', { name: 'Continue' }))
    expect(await screen.findByRole('heading', { name: 'Create your profile' })).toBeInTheDocument()
    expect(screen.getByRole('progressbar', { name: 'Profile completeness' })).toBeInTheDocument()
    const me = calls.find((c) => c.path === '/api/students/me')
    expect(me.headers['X-User-Id']).toBe(id)
    expect(me.headers['X-User-Email']).toBe(email)
  })

  it('shows an inline error for an invalid e-mail address', async () => {
    const calls = mockApi([])
    render(
      <MemoryRouter initialEntries={['/']}>
        <ToastProvider><AuthProvider><CatalogProvider><App /></CatalogProvider></AuthProvider></ToastProvider>
      </MemoryRouter>,
    )
    await userEvent.type(screen.getByLabelText('E-mail'), 'not-an-email')
    await userEvent.click(screen.getByRole('button', { name: 'Continue' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Enter a valid e-mail address.')
    expect(calls).toHaveLength(0)
  })
})
