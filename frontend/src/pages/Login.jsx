import { useState } from 'react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom'
import { useAuth } from '../auth/AuthContext'
import { emailId } from '../auth/emailId'
import { Button, Field, Spinner } from '../components/ui'
import { useDocumentTitle } from '../hooks'

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

function DevLogin() {
  const { loginDev } = useAuth()
  const [email, setEmail] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  // Dev login has no password and is for local demos only.
  async function continueWithEmail(e) {
    e.preventDefault()
    const normalizedEmail = email.trim().toLowerCase()
    if (!EMAIL_PATTERN.test(normalizedEmail)) {
      setError('Enter a valid e-mail address.')
      return
    }

    setEmail(normalizedEmail)
    setError('')
    setBusy(true)
    try {
      const id = await emailId(normalizedEmail)
      await loginDev({ id, email: normalizedEmail })
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not start e-mail login. Please try again.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <form onSubmit={continueWithEmail} noValidate className="card p-5 space-y-4">
      <Field label="E-mail" hint="Use any e-mail address you can access" error={error}>
        {(p) => <input {...p} className="input min-h-[44px]" type="email" required autoComplete="email"
                       placeholder="yourname@gmail.com" value={email}
                       onChange={(e) => { setEmail(e.target.value); setError('') }} />}
      </Field>
      <Button type="submit" loading={busy} className="min-h-[44px]">Continue</Button>
    </form>
  )
}

function SupabaseLogin() {
  const { signInSupabase, signUpSupabase, resendSignupOtpSupabase } = useAuth()
  const location = useLocation()
  const navigate = useNavigate()
  const [creatingAccount, setCreatingAccount] = useState(false)
  const [existingAccount, setExistingAccount] = useState(false)
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')

  async function submit(event) {
    event.preventDefault()
    setBusy(true)
    setError('')
    setMessage('')
    setExistingAccount(false)
    try {
      if (creatingAccount) {
        const normalizedEmail = email.trim().toLowerCase()
        const result = await signUpSupabase(name.trim(), normalizedEmail, password)
        if (result.status === 'existing_confirmed_account') {
          setCreatingAccount(false)
          setMessage('This e-mail already has a verified account. Sign in with your password.')
        } else if (result.status === 'existing_account') {
          setExistingAccount(true)
          setMessage('This e-mail may already be registered. Sign in if it is verified, or resend a verification code if it is not.')
        } else {
          navigate(`/verify-email?email=${encodeURIComponent(normalizedEmail)}`)
        }
      }
      else {
        await signInSupabase(email.trim(), password)
      }
    } catch (err) {
      if (err?.code === 'email_not_confirmed') {
        setExistingAccount(true)
        setMessage('This account has not verified its e-mail. Resend a verification code, then sign in.')
      } else {
        setError(err instanceof Error ? err.message : 'Authentication failed. Please try again.')
      }
    } finally {
      setBusy(false)
    }
  }

  async function resendVerificationCode() {
    setBusy(true)
    setError('')
    setMessage('')
    try {
      const normalizedEmail = email.trim().toLowerCase()
      await resendSignupOtpSupabase(normalizedEmail)
      navigate(`/verify-email?email=${encodeURIComponent(normalizedEmail)}`)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not resend the verification code. Please try again.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <form className="card p-5 space-y-4" onSubmit={submit}>
      {location.state?.passwordResetSuccess && (
        <p role="status" className="text-green-800 text-sm">
          Your password has been reset successfully. Please sign in with your new password.
        </p>
      )}
      {location.state?.passwordResetCleanupError && (
        <p role="alert" className="text-red-700 text-sm">
          The password was reset, but the recovery session could not be cleared: {location.state.passwordResetCleanupError}
          Sign in with your new password to continue.
        </p>
      )}
      {creatingAccount && (
        <Field label="Full name">
          {(p) => <input {...p} className="input" type="text" required maxLength={100}
                         autoComplete="name" value={name}
                         onChange={(e) => setName(e.target.value)} />}
        </Field>
      )}
      <Field label="E-mail" hint="Use any e-mail address you can access">
        {(p) => <input {...p} className="input" type="email" required value={email} onChange={(e) => {
          setEmail(e.target.value)
          setExistingAccount(false)
          setError('')
          setMessage('')
        }} autoComplete="email" />}
      </Field>
      <Field label="Password" hint="At least 6 characters.">
        {(p) => <input {...p} className="input" type="password" required minLength={6} value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" />}
      </Field>
      {error && <p role="alert" className="text-red-700 text-sm">{error}</p>}
      {message && <p role="status" className="text-green-800 text-sm">{message}</p>}
      <div className="flex flex-wrap gap-2">
        <Button type="submit" loading={busy}>{creatingAccount ? 'Create account' : 'Sign in'}</Button>
        <Button type="button" variant="secondary" disabled={busy}
                onClick={() => {
                  setCreatingAccount((current) => !current)
                  setExistingAccount(false)
                  setError('')
                  setMessage('')
                }}>
          {creatingAccount ? 'Back to sign in' : 'Create account'}
        </Button>
        {existingAccount && (
          <Button type="button" variant="secondary" loading={busy} onClick={resendVerificationCode}>
            Resend verification code
          </Button>
        )}
      </div>
      <p className="text-sm">
        <Link to="/forgot-password" className="text-brand-700 underline">Forgot password?</Link>
      </p>
    </form>
  )
}

export default function Login() {
  useDocumentTitle('Log in')
  const { status, mode, profile, recoverySession } = useAuth()
  if (status === 'loading') return <div className="max-w-md mx-auto p-6"><Spinner /></div>
  if (status === 'ready' && !recoverySession) return <Navigate to={profile ? '/' : '/onboarding'} replace />

  return (
    <div className="min-h-screen">
      <div className="max-w-3xl mx-auto px-4 sm:px-6 py-10">
        <div className="flex items-center gap-3 mb-6">
          <img src="/favicon.svg" alt="" width="40" height="40" />
          <span className="text-xl font-bold text-brand-900">ACE TeamUp</span>
        </div>
        <h1 className="mb-2">Find the right team for your next hackathon</h1>
        <p className="text-ink-soft mb-8 max-w-xl">
          Tell us what you are good at. We suggest teammates from other colleges who fill the gaps in your team,
          and we explain every suggestion.
        </p>
        {mode === 'dev' ? <DevLogin /> : <SupabaseLogin />}
        <p className="text-xs text-ink-soft mt-10">
          Proposed extension for AllCollegeEvent.com. Independent prototype with sample data. Not official ACE UI.
        </p>
      </div>
    </div>
  )
}
