import { useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Plus, X } from 'lucide-react'
import { students } from '../api/endpoints'
import { useAuth } from '../auth/AuthContext'
import { useCatalog } from '../components/CatalogContext'
import { useToast } from '../components/Toast'
import { Button, CompletenessBar, Field, PageHeader, Spinner, ErrorBox } from '../components/ui'
import { RoleAvatar } from '../components/Characters'
import { useDocumentTitle } from '../hooks'

const SUGGESTED_INTERESTS = ['healthcare', 'ai', 'data', 'web', 'education', 'iot', 'sustainability', 'mobile']
const VISIBILITY = [
  ['everyone', 'Everyone', 'Appear in event matches and when students browse.'],
  ['event_only', 'Event matches only', 'Appear in event matches, but not when students browse.'],
  ['hidden', 'Hidden', 'Nobody can find you. You can still invite others.'],
]

export function emptyForm(profile) {
  if (!profile) {
    return { name: '', college: '', bio: '', phone: '', visibility: 'everyone', projects_count: 0,
             competitions_count: 0, skills: {}, preferred_role_ids: [], interests: [], weekdays: false,
             weekends: false, hours_per_week: 6 }
  }
  return {
    name: profile.name, college: profile.college, bio: profile.bio || '', phone: profile.phone || '',
    visibility: profile.visibility, projects_count: profile.projects_count, competitions_count: profile.competitions_count,
    skills: Object.fromEntries(profile.skills.map((s) => [s.skill_id, { level: s.level, proof_link: s.proof_link || '' }])),
    preferred_role_ids: profile.preferred_roles.map((r) => r.id), interests: [...profile.interests],
    weekdays: profile.availability.weekdays, weekends: profile.availability.weekends,
    hours_per_week: profile.availability.hours_per_week,
  }
}

/** Mirrors the backend's completeness rules so the bar moves while the student types. */
export function computeCompleteness(form) {
  const skills = Object.values(form.skills)
  const parts = [
    ['Name and college', 20, Boolean(form.name.trim() && form.college.trim())],
    ['At least one skill', 20, skills.length > 0],
    ['Preferred roles', 15, form.preferred_role_ids.length > 0],
    ['Availability', 15, form.weekdays || form.weekends || form.hours_per_week > 0],
    ['Interests', 10, form.interests.length > 0],
    ['A proof link on at least one skill', 10, skills.some((s) => s.proof_link.trim())],
    ['Short bio', 5, Boolean(form.bio.trim())],
    ['Projects or competitions', 5, form.projects_count + form.competitions_count > 0],
  ]
  return {
    percent: parts.reduce((sum, [, points, ok]) => sum + (ok ? points : 0), 0),
    missing: parts.filter(([, , ok]) => !ok).map(([label]) => label),
  }
}

export function toRequestBody(form) {
  return {
    name: form.name.trim(), college: form.college.trim(), phone: form.phone.trim() || null, bio: form.bio.trim() || null,
    visibility: form.visibility, projects_count: Number(form.projects_count) || 0,
    competitions_count: Number(form.competitions_count) || 0,
    skills: Object.entries(form.skills).map(([id, s]) => ({
      skill_id: Number(id), level: s.level, proof_link: s.proof_link.trim() || null,
    })),
    preferred_role_ids: form.preferred_role_ids, interests: form.interests,
    weekdays: form.weekdays, weekends: form.weekends, hours_per_week: Number(form.hours_per_week) || 0,
  }
}

const STEPS = ['About you', 'Skills and roles', 'Availability and interests']

export default function ProfileForm({ mode }) {
  const creating = mode === 'create'
  useDocumentTitle(creating ? 'Create your profile' : 'My profile')
  const { profile, identity, setProfile } = useAuth()
  const { roles, skills, levels, ready, error: catalogError } = useCatalog()
  const toast = useToast()
  const navigate = useNavigate()

  const [form, setForm] = useState(() => ({
    ...emptyForm(creating ? null : profile),
    name: creating ? identity?.name || '' : profile.name,
  }))
  const [step, setStep] = useState(0)
  const [errors, setErrors] = useState({})
  const [saving, setSaving] = useState(false)
  const [customInterest, setCustomInterest] = useState('')

  const completeness = useMemo(() => computeCompleteness(form), [form])
  const skillsByRole = useMemo(() => {
    const map = new Map(roles.map((r) => [r.id, { role: r, skills: [] }]))
    skills.forEach((s) => map.get(s.role_id)?.skills.push(s))
    return [...map.values()]
  }, [roles, skills])
  const skillName = (id) => skills.find((s) => s.id === Number(id))?.name

  const set = (patch) => setForm((f) => ({ ...f, ...patch }))
  const toggleRole = (id) =>
    set({ preferred_role_ids: form.preferred_role_ids.includes(id) ? form.preferred_role_ids.filter((r) => r !== id) : [...form.preferred_role_ids, id] })
  const toggleSkill = (id) => {
    const next = { ...form.skills }
    if (next[id]) delete next[id]
    else next[id] = { level: 'beginner', proof_link: '' }
    set({ skills: next })
  }
  const setSkill = (id, patch) => set({ skills: { ...form.skills, [id]: { ...form.skills[id], ...patch } } })
  const toggleInterest = (tag) =>
    set({ interests: form.interests.includes(tag) ? form.interests.filter((t) => t !== tag) : form.interests.length < 10 ? [...form.interests, tag] : form.interests })
  const addCustomInterest = () => {
    const tag = customInterest.trim().toLowerCase()
    if (tag && tag.length <= 30 && !form.interests.includes(tag) && form.interests.length < 10) set({ interests: [...form.interests, tag] })
    setCustomInterest('')
  }

  function validate(stepIndex) {
    const found = {}
    if (stepIndex === 0) {
      if (!form.name.trim()) found.name = 'Enter your name.'
      if (!form.college.trim()) found.college = 'Enter your college.'
    }
    if (stepIndex === 1) {
      if (!Object.keys(form.skills).length && !form.preferred_role_ids.length) found.skills = 'Pick at least one skill or one role so we can match you.'
      for (const [id, s] of Object.entries(form.skills)) {
        if (s.proof_link.trim() && !/^https?:\/\//i.test(s.proof_link.trim())) found[`proof-${id}`] = 'Start the link with http:// or https://'
      }
    }
    if (stepIndex === 2) {
      if (!form.weekdays && !form.weekends) found.days = 'Pick weekdays, weekends or both. Students who list no days cannot be matched.'
    }
    setErrors(found)
    return Object.keys(found).length === 0
  }

  const next = () => validate(step) && setStep(step + 1)

  async function save() {
    for (let i = 0; i < STEPS.length; i++) {
      if (!validate(i)) { setStep(i); return }
    }
    setSaving(true)
    try {
      const body = toRequestBody(form)
      const saved = creating ? await students.create(body) : await students.update(body)
      setProfile(saved)
      toast.success(creating ? 'Profile created. Now find your team.' : 'Profile saved.')
      navigate(creating ? '/finder' : '/')
    } catch (err) {
      toast.error(err.message)
    } finally {
      setSaving(false)
    }
  }

  if (catalogError) return <ErrorBox message={catalogError} />
  if (!ready) return <Spinner />

  return (
    <div className="max-w-3xl mx-auto">
      <PageHeader title={creating ? 'Create your profile' : 'My profile'}>
        {creating ? 'Three short steps. Only your name, college, availability and one skill or role are needed.' : 'Keep your skills and availability up to date so your matches stay accurate.'}
      </PageHeader>

      <div className="card p-4 mb-5"><CompletenessBar percent={completeness.percent} />
        {completeness.missing.length > 0 && <p className="text-sm text-ink-soft mt-2">Still to add: {completeness.missing.join(', ')}.</p>}
      </div>

      <ol className="flex gap-2 mb-5" aria-label="Steps">
        {STEPS.map((label, i) => (
          <li key={label} className="flex-1">
            <button type="button" onClick={() => (i < step || validate(step)) && setStep(i)} aria-current={i === step ? 'step' : undefined}
                    className={`w-full min-h-[44px] rounded-xl px-2 text-sm font-medium border ${i === step ? 'bg-brand-600 text-white border-brand-600' : i < step ? 'bg-brand-100 text-brand-800 border-brand-200' : 'bg-white text-ink-soft border-brand-100'}`}>
              {i + 1}. {label}
            </button>
          </li>
        ))}
      </ol>

      <form className="card p-5 sm:p-6 space-y-6" onSubmit={(e) => e.preventDefault()}>
        {step === 0 && (
          <>
            <Field label="Full name" error={errors.name}>{(p) => <input {...p} className="input" value={form.name} onChange={(e) => set({ name: e.target.value })} maxLength={100} autoComplete="name" />}</Field>
            <Field label="College" error={errors.college}>{(p) => <input {...p} className="input" value={form.college} onChange={(e) => set({ college: e.target.value })} maxLength={150} />}</Field>
            <Field label="Short bio (optional)" hint="One or two lines about what you like to build.">{(p) => <textarea {...p} className="input" rows={3} maxLength={500} value={form.bio} onChange={(e) => set({ bio: e.target.value })} />}</Field>
            <div className="grid sm:grid-cols-2 gap-4">
              <Field label="Projects you have built" >{(p) => <input {...p} className="input" type="number" min="0" max="100" value={form.projects_count} onChange={(e) => set({ projects_count: e.target.value })} />}</Field>
              <Field label="Competitions you have joined">{(p) => <input {...p} className="input" type="number" min="0" max="100" value={form.competitions_count} onChange={(e) => set({ competitions_count: e.target.value })} />}</Field>
            </div>
            <Field label="Phone number (optional)" hint="Only teammates see this, and only after you connect. Leave it empty if you prefer.">
              {(p) => <input {...p} className="input" type="tel" value={form.phone} onChange={(e) => set({ phone: e.target.value })} maxLength={20} autoComplete="tel" />}
            </Field>
            <fieldset>
              <legend className="field-label">Who can find you?</legend>
              <div className="grid gap-2">
                {VISIBILITY.map(([value, label, hint]) => (
                  <label key={value} className={`flex gap-3 items-start rounded-xl border p-3 cursor-pointer min-h-[44px] ${form.visibility === value ? 'border-brand-500 bg-brand-50' : 'border-brand-100'}`}>
                    <input type="radio" name="visibility" className="mt-1 h-5 w-5 shrink-0 accent-brand-600" checked={form.visibility === value} onChange={() => set({ visibility: value })} />
                    <span><span className="block font-medium">{label}</span><span className="block text-sm text-ink-soft">{hint}</span></span>
                  </label>
                ))}
              </div>
            </fieldset>
          </>
        )}

        {step === 1 && (
          <>
            <fieldset>
              <legend className="field-label">Roles you would like to take</legend>
              <div className="flex flex-wrap gap-2">
                {roles.map((r) => {
                  const on = form.preferred_role_ids.includes(r.id)
                  return (
                    <button type="button" key={r.id} aria-pressed={on} onClick={() => toggleRole(r.id)} className={`chip ${on ? 'chip-on' : ''}`}>
                      <RoleAvatar role={r.name} size={28} panel={!on} />{r.name}
                    </button>
                  )
                })}
              </div>
            </fieldset>

            <fieldset>
              <legend className="field-label">Your skills</legend>
              <p className="field-hint mb-3">Tap a skill to add it, then choose your level. Be honest: teammates can see it.</p>
              {errors.skills && <p role="alert" className="text-sm text-red-700 mb-2">{errors.skills}</p>}
              <div className="space-y-4">
                {skillsByRole.map(({ role, skills: list }) => (
                  <div key={role.id}>
                    <p className="text-sm font-medium text-ink-soft mb-1.5">{role.name}</p>
                    <div className="flex flex-wrap gap-2">
                      {list.map((s) => {
                        const on = Boolean(form.skills[s.id])
                        return <button type="button" key={s.id} aria-pressed={on} onClick={() => toggleSkill(s.id)} className={`chip ${on ? 'chip-on' : ''}`}>{s.name}</button>
                      })}
                    </div>
                  </div>
                ))}
              </div>
            </fieldset>

            {Object.keys(form.skills).length > 0 && (
              <div className="space-y-3">
                <h3>Your level in each skill</h3>
                <p className="field-hint">{levels.map((l) => `${l.level[0].toUpperCase()}${l.level.slice(1)}: ${l.meaning.toLowerCase()}`).join('. ')}.</p>
                {Object.entries(form.skills).map(([id, s]) => (
                  <div key={id} className="rounded-xl border border-brand-100 p-3">
                    <div className="flex flex-wrap items-center gap-2 justify-between">
                      <span className="font-medium">{skillName(id)}</span>
                      <div role="radiogroup" aria-label={`Level in ${skillName(id)}`} className="flex gap-1">
                        {levels.map((l) => (
                          <button type="button" key={l.level} role="radio" aria-checked={s.level === l.level} onClick={() => setSkill(id, { level: l.level })}
                                  className={`min-h-[44px] px-3 rounded-lg text-sm border ${s.level === l.level ? 'bg-brand-600 text-white border-brand-600' : 'bg-white border-brand-200 hover:bg-brand-50'}`}>
                            {l.level[0].toUpperCase() + l.level.slice(1)}
                          </button>
                        ))}
                      </div>
                    </div>
                    <div className="mt-2">
                      <label className="field-label" htmlFor={`proof-${id}`}>Proof link (optional)</label>
                      <input id={`proof-${id}`} className="input" type="url" inputMode="url" placeholder="https://github.com/you/project" value={s.proof_link} onChange={(e) => setSkill(id, { proof_link: e.target.value })} />
                      {errors[`proof-${id}`] && <p role="alert" className="text-sm text-red-700 mt-1">{errors[`proof-${id}`]}</p>}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </>
        )}

        {step === 2 && (
          <>
            <fieldset>
              <legend className="field-label">When can you work with a team?</legend>
              <div className="flex flex-wrap gap-2">
                {[['weekdays', 'Weekdays'], ['weekends', 'Weekends']].map(([key, label]) => (
                  <label key={key} className={`chip ${form[key] ? 'chip-on' : ''}`}>
                    <input type="checkbox" className="sr-only" checked={form[key]} onChange={(e) => set({ [key]: e.target.checked })} />
                    {label}
                  </label>
                ))}
              </div>
              {errors.days && <p role="alert" className="text-sm text-red-700 mt-2">{errors.days}</p>}
            </fieldset>
            <Field label={`Hours per week: ${form.hours_per_week}`} hint="Roughly how many hours you can give during the event.">
              {(p) => <input {...p} className="w-full accent-brand-600 h-11" type="range" min="0" max="40" step="1" value={form.hours_per_week} onChange={(e) => set({ hours_per_week: e.target.value })} />}
            </Field>
            <fieldset>
              <legend className="field-label">Interests</legend>
              <p className="field-hint mb-2">Themes you enjoy. We compare them with the event&apos;s theme.</p>
              <div className="flex flex-wrap gap-2 mb-3">
                {[...new Set([...SUGGESTED_INTERESTS, ...form.interests])].map((tag) => {
                  const on = form.interests.includes(tag)
                  return <button type="button" key={tag} aria-pressed={on} onClick={() => toggleInterest(tag)} className={`chip ${on ? 'chip-on' : ''}`}>{tag}{on && <X size={14} aria-hidden="true" />}</button>
                })}
              </div>
              <div className="flex gap-2">
                <input className="input" aria-label="Add your own interest" placeholder="Add your own" value={customInterest} maxLength={30}
                       onChange={(e) => setCustomInterest(e.target.value)} onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); addCustomInterest() } }} />
                <Button type="button" variant="secondary" onClick={addCustomInterest}><Plus size={18} aria-hidden="true" />Add</Button>
              </div>
            </fieldset>
          </>
        )}

        <div className="flex justify-between gap-2 pt-2 border-t border-brand-100">
          <Button type="button" variant="secondary" disabled={step === 0} onClick={() => setStep(step - 1)}>Back</Button>
          {step < STEPS.length - 1
            ? <Button type="button" onClick={next}>Next</Button>
            : <Button type="button" onClick={save} loading={saving}>{creating ? 'Create my profile' : 'Save changes'}</Button>}
        </div>
      </form>
    </div>
  )
}
