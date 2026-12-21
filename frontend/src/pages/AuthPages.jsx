import { useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { useAuth } from '../auth/AuthContext'
import { Button, Field, Spinner } from '../components/ui'
import { useDocumentTitle } from '../hooks'

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/
const RECOVERY_LINK_ERROR_CODES = [
  'bad_jwt',
  'flow_state_expired',
  'flow_state_not_found',
  'otp_expired',
  'session_expired',
  'session_not_found',
]

function isExpiredRecoveryError(error) {
  return RECOVERY_LINK_ERROR_CODES.includes(error?.code) ||
    /\b(expired|invalid)\b.*\b(token|link|session)\b|\b(token|link|session)\b.*\b(expired|invalid)\b/i.test(error?.message || '')
}

function AuthPage({ title, children }) {
  return (
    <div className="min-h-screen">
      <div className="max-w-3xl mx-auto px-4 sm:px-6 py-10">
        <Link to="/login" className="flex items-center gap-3 mb-6 no-underline">
          <img src="/favicon.svg" alt="" width="40" height="40" />
          <span className="text-xl font-bold text-brand-900">ACE TeamUp</span>
        </Link>
        <h1 className="mb-2">{title}</h1>
        <div className="max-w-md">{children}</div>
      </div>
    </div>
  )
}

export function VerifyEmail() {
  useDocumentTitle('Verify your e-mail')
  const { verifyEmailOtpSupabase, resendSignupOtpSupabase, mode } = useAuth()
  const [searchParams] = useSearchParams()
  const navigate = useNavigate()
  const [email, setEmail] = useState(searchParams.get('email') || '')
  const [token, setToken] = useState('')
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')

  async function submit(event) {
    event.preventDefault()
    if (!EMAIL_PATTERN.test(email.trim())) {
      setError('Enter a valid e-mail address.')
      return
    }
    if (!/^\d{6}$/.test(token.trim())) {
      setError('Enter the 6-digit code from your e-mail.')
      return
    }
    setBusy(true)
    setMessage('')
    setError('')
    try {
      await verifyEmailOtpSupabase(email.trim().toLowerCase(), token.trim())
      navigate('/', { replace: true })
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not verify the code. Please try again.')
    } finally {
      setBusy(false)
    }
  }

  async function resendCode() {
    if (!EMAIL_PATTERN.test(email.trim())) {
      setError('Enter a valid e-mail address.')
      return
    }
    setBusy(true)
    setMessage('')
    setError('')
    try {
      await resendSignupOtpSupabase(email.trim().toLowerCase())
      setMessage('If this e-mail has an unverified signup, a new verification code is on its way.')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not resend the verification code. Please try again.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <AuthPage title="Verify your e-mail">
      {mode !== 'supabase' ? (
        <div className="card p-5 space-y-4">
          <p>Email verification is available when Supabase authentication is enabled.</p>
          <Link to="/login" className="btn-secondary inline-flex">Back to login</Link>
        </div>
      ) : (
        <form onSubmit={submit} noValidate className="card p-5 space-y-4">
          <p className="text-ink-soft">Enter the one-time code sent to your e-mail address.</p>
          <Field label="E-mail">
            {(p) => <input {...p} className="input" type="email" required autoComplete="email"
                           value={email} onChange={(event) => setEmail(event.target.value)} />}
          </Field>
          <Field label="Verification code">
            {(p) => <input {...p} className="input" type="text" required minLength={6} maxLength={6}
                           pattern="[0-9]{6}" autoComplete="one-time-code" inputMode="numeric"
                           value={token} onChange={(event) => setToken(event.target.value.replace(/\D/g, ''))} />}
          </Field>
          {error && <p role="alert" className="text-red-700 text-sm">{error}</p>}
          {message && <p role="status" className="text-green-800 text-sm">{message}</p>}
          <Button type="submit" loading={busy}>Verify e-mail</Button>
          <Button type="button" variant="secondary" loading={busy} onClick={resendCode}>
            Resend verification code
          </Button>
          <p className="text-sm"><Link to="/login" className="text-brand-700 underline">Back to login</Link></p>
        </form>
      )}
    </AuthPage>
  )
}

export function ForgotPassword() {
  useDocumentTitle('Forgot password')
  const { requestPasswordResetSupabase, mode } = useAuth()
  const [email, setEmail] = useState('')
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')

  async function submit(event) {
    event.preventDefault()
    setBusy(true)
    setError('')
    setMessage('')
    try {
      await requestPasswordResetSupabase(email.trim().toLowerCase())
      setMessage('If an account exists for that e-mail, a password reset link is on its way.')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not request a password reset. Please try again.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <AuthPage title="Forgot password">
      {mode !== 'supabase' ? (
        <div className="card p-5 space-y-4">
          <p>Password recovery is available when Supabase authentication is enabled.</p>
          <Link to="/login" className="btn-secondary inline-flex">Back to login</Link>
        </div>
      ) : (
        <form onSubmit={submit} className="card p-5 space-y-4">
          <p className="text-ink-soft">Enter the e-mail address on your account to receive a reset link.</p>
          <Field label="E-mail">
            {(p) => <input {...p} className="input" type="email" required autoComplete="email"
                           value={email} onChange={(event) => setEmail(event.target.value)} />}
          </Field>
          {error && <p role="alert" className="text-red-700 text-sm">{error}</p>}
          {message && <p role="status" className="text-green-800 text-sm">{message}</p>}
          <Button type="submit" loading={busy}>Send reset link</Button>
          <p className="text-sm"><Link to="/login" className="text-brand-700 underline">Back to login</Link></p>
        </form>
      )}
    </AuthPage>
  )
}

export function ResetPassword() {
  useDocumentTitle('Reset password')
  const { updatePasswordSupabase, logout, recoverySession, status, mode } = useAuth()
  const navigate = useNavigate()
  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [linkExpired, setLinkExpired] = useState(false)
  const [cleanupWarning, setCleanupWarning] = useState('')
  const [error, setError] = useState('')

  async function submit(event) {
    event.preventDefault()
    setError('')
    if (password !== confirmPassword) {
      setError('Passwords do not match.')
      return
    }
    setBusy(true)
    try {
      await updatePasswordSupabase(password)
      let logoutError = ''
      try {
        await logout()
      } catch (err) {
        logoutError = err instanceof Error ? err.message : 'The recovery session could not be cleared.'
      }
      navigate('/login', {
        replace: true,
        state: {
          passwordResetSuccess: true,
          ...(logoutError ? { passwordResetCleanupError: logoutError } : {}),
        },
      })
    } catch (err) {
      if (isExpiredRecoveryError(err)) {
        setLinkExpired(true)
        try {
          await logout()
        } catch (logoutError) {
          setCleanupWarning(logoutError instanceof Error ? logoutError.message : 'The recovery session could not be cleared.')
        }
      } else {
        setError(err instanceof Error ? err.message : 'Could not reset your password. Please try again.')
      }
    } finally {
      setBusy(false)
    }
  }

  return (
    <AuthPage title="Reset password">
      {mode !== 'supabase' ? (
        <div className="card p-5 space-y-4">
          <p>Password recovery is available when Supabase authentication is enabled.</p>
          <Link to="/login" className="btn-secondary inline-flex">Back to login</Link>
        </div>
      ) : status === 'loading' ? (
        <Spinner />
      ) : linkExpired || !recoverySession ? (
        <div className="card p-5 space-y-4">
          <p role="alert">This password-reset link is invalid or expired. Request another reset email to continue.</p>
          {cleanupWarning && <p role="alert">{cleanupWarning}</p>}
          <Link to="/forgot-password" className="btn-primary inline-flex">Request another reset email</Link>
          <p className="text-sm"><Link to="/login" className="text-brand-700 underline">Back to login</Link></p>
        </div>
      ) : (
        <form onSubmit={submit} className="card p-5 space-y-4">
          <Field label="New password" hint="At least 6 characters.">
            {(p) => <input {...p} className="input" type="password" required minLength={6}
                           autoComplete="new-password" value={password}
                           onChange={(event) => setPassword(event.target.value)} />}
          </Field>
          <Field label="Confirm new password">
            {(p) => <input {...p} className="input" type="password" required minLength={6}
                           autoComplete="new-password" value={confirmPassword}
                           onChange={(event) => setConfirmPassword(event.target.value)} />}
          </Field>
          {error && <p role="alert" className="text-red-700 text-sm">{error}</p>}
          <Button type="submit" loading={busy}>Update password</Button>
        </form>
      )}
    </AuthPage>
  )
}
