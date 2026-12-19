import { forwardRef, useEffect, useId, useRef } from 'react'
import { Link } from 'react-router-dom'
import { Loader2, ShieldCheck, TriangleAlert, Info, Check } from 'lucide-react'

export function Spinner({ label = 'Loading' }) {
  return (
    <div className="flex items-center gap-2 text-ink-soft py-6" role="status">
      <Loader2 className="animate-spin" size={20} aria-hidden="true" />
      <span>{label}…</span>
    </div>
  )
}

export function ErrorBox({ message, onRetry }) {
  return (
    <div role="alert" className="rounded-xl border border-red-300 bg-red-50 text-red-900 p-4 flex flex-col sm:flex-row sm:items-center gap-3">
      <TriangleAlert size={20} aria-hidden="true" className="shrink-0" />
      <p className="flex-1">{message}</p>
      {onRetry && <button className="btn-secondary btn-sm" onClick={onRetry}>Try again</button>}
    </div>
  )
}

export function EmptyState({ title, children, action }) {
  return (
    <div className="card p-8 text-center">
      <h2 className="mb-1">{title}</h2>
      <div className="text-ink-soft max-w-md mx-auto">{children}</div>
      {action && <div className="mt-4 flex justify-center">{action}</div>}
    </div>
  )
}

export function Button({ variant = 'primary', size, loading, children, className = '', ...rest }) {
  const base = { primary: 'btn-primary', secondary: 'btn-secondary', ghost: 'btn-ghost', danger: 'btn-danger' }[variant]
  return (
    <button className={`${base} ${size === 'sm' ? 'btn-sm' : ''} ${className}`} disabled={loading || rest.disabled} {...rest}>
      {loading && <Loader2 className="animate-spin" size={18} aria-hidden="true" />}
      {children}
    </button>
  )
}

export function ButtonLink({ variant = 'primary', size, children, className = '', ...rest }) {
  const base = { primary: 'btn-primary', secondary: 'btn-secondary', ghost: 'btn-ghost' }[variant]
  return (
    <Link className={`${base} ${size === 'sm' ? 'btn-sm' : ''} ${className}`} {...rest}>
      {children}
    </Link>
  )
}

export const Field = forwardRef(function Field({ label, hint, error, children, id }, ref) {
  const auto = useId()
  const fid = id || auto
  return (
    <div ref={ref}>
      <label className="field-label" htmlFor={fid}>{label}</label>
      {typeof children === 'function' ? children({ id: fid, 'aria-describedby': hint ? `${fid}-hint` : undefined, 'aria-invalid': error ? true : undefined }) : children}
      {hint && <p id={`${fid}-hint`} className="field-hint">{hint}</p>}
      {error && <p className="text-sm text-red-700 mt-1" role="alert">{error}</p>}
    </div>
  )
})

/** Accessible modal built on the native <dialog> element (focus trap and Esc come free). */
export function Modal({ title, onClose, children, footer }) {
  const ref = useRef(null)
  const titleId = useId()
  useEffect(() => {
    const el = ref.current
    if (!el) return
    if (typeof el.showModal === 'function') el.showModal()
    else el.setAttribute('open', '')
    return () => {
      if (typeof el.close === 'function' && el.open) el.close()
    }
  }, [])
  return (
    <dialog ref={ref} aria-labelledby={titleId} onCancel={(e) => { e.preventDefault(); onClose() }}
            onClick={(e) => { if (e.target === ref.current) onClose() }}
            className="backdrop:bg-brand-900/50 rounded-2xl p-0 w-[min(94vw,34rem)] max-h-[90vh] overflow-auto shadow-card text-ink">
      <div className="p-5 sm:p-6">
        <h2 id={titleId} className="mb-4">{title}</h2>
        {children}
        {footer && <div className="mt-5 flex flex-wrap justify-end gap-2">{footer}</div>}
      </div>
    </dialog>
  )
}

export function VerifiedTag() {
  return <span className="tag-ok"><ShieldCheck size={14} aria-hidden="true" />Verified</span>
}
export function SampleTag({ label = 'Sample data' }) {
  return <span className="tag-info"><Info size={14} aria-hidden="true" />{label}</span>
}
export function LevelTag({ level }) {
  const text = { beginner: 'Beginner', intermediate: 'Intermediate', advanced: 'Advanced' }[level] || level
  const cls = level === 'advanced' ? 'tag-ok' : level === 'intermediate' ? 'tag-info' : 'tag-warn'
  return <span className={cls}>{text}</span>
}

const STATUS = {
  pending: ['tag-warn', 'Waiting for a reply'],
  accepted: ['tag-ok', 'Accepted'],
  declined: ['tag-bad', 'Declined'],
  withdrawn: ['tag-neutral', 'Withdrawn'],
  expired: ['tag-neutral', 'Expired'],
  todo: ['tag-neutral', 'To do'],
  in_progress: ['tag-warn', 'In progress'],
  done: ['tag-ok', 'Done'],
}
export function StatusTag({ status }) {
  const [cls, text] = STATUS[status] || ['tag-neutral', status]
  return <span className={cls}>{status === 'accepted' || status === 'done' ? <Check size={14} aria-hidden="true" /> : null}{text}</span>
}

export function CompletenessBar({ percent }) {
  return (
    <div>
      <div className="flex justify-between text-sm mb-1">
        <span className="font-medium">Profile completeness</span>
        <span>{percent}%</span>
      </div>
      <div className="h-3 rounded-full bg-brand-100 overflow-hidden" role="progressbar" aria-label="Profile completeness"
           aria-valuemin={0} aria-valuemax={100} aria-valuenow={percent}>
        <div className="h-full bg-brand-600 rounded-full transition-[width]" style={{ width: `${percent}%` }} />
      </div>
    </div>
  )
}

/** Match score ring. The number and the band word are both written, never colour alone. */
export function bandFor(score) {
  if (score >= 75) return 'Strong fit'
  if (score >= 55) return 'Good fit'
  return 'Possible fit'
}
export function ScoreRing({ value, size = 76 }) {
  const r = 30
  const c = 2 * Math.PI * r
  return (
    <div className="flex flex-col items-center" style={{ width: size }}>
      <svg viewBox="0 0 76 76" width={size} height={size} role="img" aria-label={`Compatibility ${value} out of 100`}>
        <circle cx="38" cy="38" r={r} fill="none" stroke="#E0F2FE" strokeWidth="8" />
        <circle cx="38" cy="38" r={r} fill="none" stroke="#0369A1" strokeWidth="8" strokeLinecap="round"
                strokeDasharray={`${(Math.max(0, Math.min(100, value)) / 100) * c} ${c}`} transform="rotate(-90 38 38)" />
        <text x="38" y="44" textAnchor="middle" fontSize="20" fontWeight="700" fill="#0C3553">{Math.round(value)}</text>
      </svg>
      <span className="text-xs font-medium text-brand-800 -mt-1">{bandFor(value)}</span>
    </div>
  )
}

export function PageHeader({ title, children, actions }) {
  return (
    <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-3 mb-6">
      <div>
        <h1>{title}</h1>
        {children && <p className="text-ink-soft mt-1 max-w-2xl">{children}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  )
}

export function formatDate(value) {
  if (!value) return ''
  const d = new Date(value)
  if (Number.isNaN(d.getTime())) return String(value)
  return d.toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' })
}

export function timeAgo(value) {
  if (!value) return 'never'
  const seconds = Math.max(0, (Date.now() - new Date(value).getTime()) / 1000)
  if (seconds < 90) return 'just now'
  const units = [['day', 86400], ['hour', 3600], ['minute', 60]]
  for (const [name, size] of units) {
    if (seconds >= size) {
      const n = Math.floor(seconds / size)
      return `${n} ${name}${n === 1 ? '' : 's'} ago`
    }
  }
  return 'just now'
}
