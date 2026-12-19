import { vi } from 'vitest'

/**
 * Replace fetch with a tiny router. routes: [[METHOD, /path-regex/, (info) => body | [status, body]], ...]
 * Returns the list of calls so tests can check what the app sent.
 */
export function mockApi(routes) {
  const calls = []
  globalThis.fetch = vi.fn(async (url, init = {}) => {
    const u = new URL(url)
    const method = (init.method || 'GET').toUpperCase()
    const body = init.body ? JSON.parse(init.body) : undefined
    calls.push({ method, path: u.pathname, search: u.search, body, headers: init.headers })
    for (const [m, pattern, respond] of routes) {
      if (m === method && pattern.test(u.pathname)) {
        const out = typeof respond === 'function' ? respond({ body, url: u }) : respond
        const [status, payload] = Array.isArray(out) && typeof out[0] === 'number' ? out : [200, out]
        if (status === 204) return new Response(null, { status })
        return new Response(JSON.stringify(payload), { status, headers: { 'Content-Type': 'application/json' } })
      }
    }
    return new Response(JSON.stringify({ detail: `No mock for ${method} ${u.pathname}` }), { status: 404 })
  })
  return calls
}

export const ROLES = [
  { id: 1, name: 'ML/AI' }, { id: 2, name: 'Frontend' }, { id: 3, name: 'Backend' },
  { id: 4, name: 'UI/UX' }, { id: 5, name: 'Presenter' }, { id: 6, name: 'Researcher' },
]

const component = (label, score, weight) => ({ label, score, weight, contribution: +(score * weight).toFixed(4) })

export const CANDIDATE = {
  student_id: 'cand-1', name: 'Divya Menon', college: 'Sample Engineering College B',
  assigned_role_id: 3, assigned_role: 'Backend', match_score: 93.3, rank: 1, verified: true,
  sample_data_label: 'Sample data for demonstration', already_invited: false,
  breakdown: {
    skill: component('Skill Match', 0.87, 0.25), gap: component('Skill Gap Fill', 0.87, 0.25),
    role: component('Role Match', 1, 0.15), availability: component('Availability', 1, 0.15),
    interest: component('Interest', 0.33, 0.1), experience: component('Experience', 1, 0.1),
  },
  matched_skills: [{ skill: 'SQL', level: 'advanced' }], missing_skills: [],
  reasons: ["Fills your team's missing Backend skills: REST APIs (Advanced), SQL (Advanced)."],
  cautions: ['No proof link added for: REST APIs, SQL.'],
}

export const MATCH_RESULT = {
  event: { id: 1, name: 'AI for Healthcare Hackathon (sample event)', themes: ['healthcare'] },
  needed_roles: [{ id: 3, name: 'Backend' }, { id: 5, name: 'Presenter' }],
  required_skills: {}, priority: 'balanced', weights: {}, searcher_availability: {},
  team_coverage_before: {},
  funnel: { visible_and_eligible: 12, after_availability_filter: 9, relevant_to_needed_roles: 4, returned: 1 },
  results: [CANDIDATE], grouped_by_role: { Backend: ['cand-1'], Presenter: [] },
  not_found: null, disclaimer: 'The score is a compatibility guide built from self-declared profile data.',
}

export const TEAM_DETAIL = {
  team: { id: 'team-1', name: 'Team Neural Nest (sample)', goal: 'Build a health assistant', event_id: 1,
          event_name: 'AI for Healthcare Hackathon (sample event)', status: 'open', max_size: 5, slots_filled: 3, slots_open: 2 },
  members: [
    { student_id: 'm1', name: 'Arjun Kumar', college: 'A', role: 'ML/AI', is_lead: true, verified: true, last_active_at: new Date().toISOString(), contact: { email: 'arjun@sample-a.ac.in', phone: null } },
    { student_id: 'm2', name: 'Priya Sharma', college: 'B', role: 'Frontend', is_lead: false, verified: true, last_active_at: new Date().toISOString(), contact: { email: 'priya@sample-b.ac.in', phone: null } },
    { student_id: 'm3', name: 'Meera Nair', college: 'C', role: 'UI/UX', is_lead: false, verified: true, last_active_at: new Date().toISOString(), contact: { email: 'meera@sample-c.ac.in', phone: null } },
  ],
  needed_roles: [{ id: 3, name: 'Backend' }, { id: 5, name: 'Presenter' }],
  skill_gap: { summary: 'Missing: Backend, Presenter', missing_roles: ['Backend', 'Presenter'], weak_or_missing_skills: [], roles: [], slots: { filled: 3, max: 5, open: 2 } },
  tasks: [], links: [],
}
