import { beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Navigate, Route, Routes } from 'react-router-dom'

const { supabaseMock, studentsMock } = vi.hoisted(() => ({
  supabaseMock: {
    auth: {
      getSession: vi.fn(),
      onAuthStateChange: vi.fn(),
      signInWithPassword: vi.fn(),
      signUp: vi.fn(),
      resend: vi.fn(),
      verifyOtp: vi.fn(),
      resetPasswordForEmail: vi.fn(),
      updateUser: vi.fn(),
      signOut: vi.fn(),
    },
  },
  studentsMock: { me: vi.fn() },
}))
let nextAuthEvent = null

vi.mock('../auth/supabaseClient', () => ({ supabase: supabaseMock }))
vi.mock('../api/endpoints', () => ({ students: studentsMock }))

let AuthProvider
let useAuth
let Login
let VerifyEmail
let ForgotPassword
let ResetPassword

beforeAll(async () => {
  vi.stubEnv('VITE_AUTH_MODE', 'supabase')
  ;({ AuthProvider, useAuth } = await import('../auth/AuthContext'))
  ;({ default: Login } = await import('../pages/Login'))
  ;({ VerifyEmail, ForgotPassword, ResetPassword } = await import('../pages/AuthPages'))
})

beforeEach(() => {
  vi.clearAllMocks()
  window.sessionStorage.clear()
  nextAuthEvent = null
  supabaseMock.auth.getSession.mockResolvedValue({ data: { session: null } })
  supabaseMock.auth.onAuthStateChange.mockImplementation((callback) => {
    if (nextAuthEvent) callback(nextAuthEvent.event, nextAuthEvent.session)
    return {
      data: { subscription: { unsubscribe: vi.fn() } },
    }
  })
  supabaseMock.auth.signUp.mockResolvedValue({
    data: { session: null, user: { id: 'student-1', email: 'student@example.com' } },
    error: null,
  })
  supabaseMock.auth.resend.mockResolvedValue({ error: null })
  supabaseMock.auth.signInWithPassword.mockResolvedValue({
    data: {
      session: { access_token: 'signed-in-token', user: { id: 'student-1', email: 'student@example.com' } },
      user: { id: 'student-1', email: 'student@example.com' },
    },
    error: null,
  })
  supabaseMock.auth.verifyOtp.mockResolvedValue({
    data: {
      session: { access_token: 'verified-token', user: { id: 'student-1', email: 'student@example.com' } },
      user: { id: 'student-1', email: 'student@example.com' },
    },
    error: null,
  })
  supabaseMock.auth.resetPasswordForEmail.mockResolvedValue({ error: null })
  supabaseMock.auth.updateUser.mockResolvedValue({ error: null })
  supabaseMock.auth.signOut.mockResolvedValue({ error: null })
  studentsMock.me.mockResolvedValue({ id: 'student-1', name: 'Student' })
})

function TestRoutes() {
  const { status, logout } = useAuth()
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/verify-email" element={<VerifyEmail />} />
      <Route path="/forgot-password" element={<ForgotPassword />} />
      <Route path="/reset-password" element={<ResetPassword />} />
      <Route path="/" element={status === 'loading'
        ? <div>Loading</div>
        : status === 'ready'
          ? <div><h1>Home</h1><button onClick={() => logout().catch(() => {})}>Log out test</button></div>
          : <Navigate to="/login" replace />} />
    </Routes>
  )
}

function renderAuth(initialEntry) {
  return render(
    <MemoryRouter initialEntries={[initialEntry]}>
      <AuthProvider><TestRoutes /></AuthProvider>
    </MemoryRouter>,
  )
}

function startRecoverySession({ restored = false } = {}) {
  const session = {
    access_token: 'recovery-token',
    user: { id: 'student-1', email: 'student@example.com' },
  }
  supabaseMock.auth.getSession.mockResolvedValue({ data: { session } })
  if (restored) {
    window.sessionStorage.setItem('aceteamup.passwordRecovery', '1')
  } else {
    nextAuthEvent = { event: 'PASSWORD_RECOVERY', session }
  }
}

describe('Supabase authentication flows', () => {
  it('lets an existing verified user sign in with email and password', async () => {
    renderAuth('/login')
    await userEvent.type(await screen.findByLabelText('E-mail'), 'student@example.com')
    await userEvent.type(screen.getByLabelText('Password'), 'secure-pass')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))

    expect(await screen.findByRole('heading', { name: 'Home' })).toBeInTheDocument()
    expect(supabaseMock.auth.signInWithPassword).toHaveBeenCalledWith({
      email: 'student@example.com',
      password: 'secure-pass',
    })
    expect(supabaseMock.auth.verifyOtp).not.toHaveBeenCalled()
    expect(supabaseMock.auth.resend).not.toHaveBeenCalled()
  })

  it('offers resend for an unconfirmed login and opens OTP entry only after resend succeeds', async () => {
    supabaseMock.auth.signInWithPassword.mockResolvedValue({
      data: { session: null, user: null },
      error: { code: 'email_not_confirmed', message: 'Email not confirmed' },
    })
    renderAuth('/login')
    await userEvent.type(await screen.findByLabelText('E-mail'), 'student@example.com')
    await userEvent.type(screen.getByLabelText('Password'), 'secure-pass')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))

    expect(await screen.findByRole('status')).toHaveTextContent(/has not verified its e-mail/i)
    expect(supabaseMock.auth.verifyOtp).not.toHaveBeenCalled()
    await userEvent.click(screen.getByRole('button', { name: 'Resend verification code' }))
    expect(supabaseMock.auth.resend).toHaveBeenCalledWith({
      type: 'signup',
      email: 'student@example.com',
    })
    expect(await screen.findByRole('heading', { name: 'Verify your e-mail' })).toBeInTheDocument()
    expect(screen.getByLabelText('Verification code')).toBeInTheDocument()
  })

  it('creates an account with a name, verifies a 6-digit OTP, and navigates to Home', async () => {
    renderAuth('/login')
    await userEvent.click(await screen.findByRole('button', { name: 'Create account' }))
    await userEvent.type(screen.getByLabelText('Full name'), 'Student Name')
    await userEvent.type(await screen.findByLabelText('E-mail'), 'student@example.com')
    await userEvent.type(screen.getByLabelText('Password'), 'secure-pass')
    await userEvent.click(screen.getByRole('button', { name: 'Create account', exact: true }))

    expect(await screen.findByRole('heading', { name: 'Verify your e-mail' })).toBeInTheDocument()
    expect(supabaseMock.auth.signUp).toHaveBeenCalledWith({
      email: 'student@example.com',
      password: 'secure-pass',
      options: { data: { name: 'Student Name' } },
    })
    await userEvent.type(screen.getByLabelText('Verification code'), '123456')
    await userEvent.click(screen.getByRole('button', { name: 'Verify e-mail' }))

    expect(await screen.findByRole('heading', { name: 'Home' })).toBeInTheDocument()
    expect(supabaseMock.auth.verifyOtp).toHaveBeenCalledWith({
      email: 'student@example.com',
      token: '123456',
      type: 'email',
    })
  })

  it('routes an obfuscated confirmed-account signup to password sign-in', async () => {
    supabaseMock.auth.signUp.mockResolvedValue({
      data: {
        session: null,
        user: { id: 'student-1', email: 'student@example.com', identities: [] },
      },
      error: null,
    })
    renderAuth('/login')
    await userEvent.click(await screen.findByRole('button', { name: 'Create account' }))
    await userEvent.type(screen.getByLabelText('Full name'), 'Student Name')
    await userEvent.type(screen.getByLabelText('E-mail'), 'student@example.com')
    await userEvent.type(screen.getByLabelText('Password'), 'secure-pass')
    await userEvent.click(screen.getByRole('button', { name: 'Create account', exact: true }))

    expect(await screen.findByRole('status')).toHaveTextContent(/already has a verified account/i)
    expect(screen.queryByRole('heading', { name: 'Verify your e-mail' })).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Sign in' })).toBeEnabled()
    expect(screen.queryByRole('button', { name: 'Resend verification code' })).not.toBeInTheDocument()
    expect(supabaseMock.auth.resend).not.toHaveBeenCalled()
  })

  it('opens OTP entry for an ambiguous duplicate only after Supabase accepts resend', async () => {
    supabaseMock.auth.signUp.mockResolvedValue({
      data: { session: null, user: null },
      error: { code: 'user_already_exists', message: 'User already registered' },
    })
    renderAuth('/login')
    await userEvent.click(await screen.findByRole('button', { name: 'Create account' }))
    await userEvent.type(screen.getByLabelText('Full name'), 'Student Name')
    await userEvent.type(screen.getByLabelText('E-mail'), 'student@example.com')
    await userEvent.type(screen.getByLabelText('Password'), 'secure-pass')
    await userEvent.click(screen.getByRole('button', { name: 'Create account', exact: true }))

    expect(await screen.findByRole('status')).toHaveTextContent(/may already be registered/i)
    expect(screen.queryByRole('heading', { name: 'Verify your e-mail' })).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Create account', exact: true })).toBeEnabled()
    await userEvent.click(screen.getByRole('button', { name: 'Resend verification code' }))

    expect(supabaseMock.auth.resend).toHaveBeenCalledWith({
      type: 'signup',
      email: 'student@example.com',
    })
    expect(await screen.findByRole('heading', { name: 'Verify your e-mail' })).toBeInTheDocument()
    expect(screen.getByLabelText('Verification code')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Verify e-mail' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Resend verification code' })).toBeInTheDocument()
  })

  it('does not open OTP entry when Supabase rejects resend and clears loading', async () => {
    supabaseMock.auth.signUp.mockResolvedValue({
      data: { session: null, user: null },
      error: { code: 'user_already_exists', message: 'User already registered' },
    })
    supabaseMock.auth.resend.mockResolvedValue({
      error: { message: 'Email rate limit exceeded' },
    })
    renderAuth('/login')
    await userEvent.click(await screen.findByRole('button', { name: 'Create account' }))
    await userEvent.type(screen.getByLabelText('Full name'), 'Student Name')
    await userEvent.type(screen.getByLabelText('E-mail'), 'student@example.com')
    await userEvent.type(screen.getByLabelText('Password'), 'secure-pass')
    await userEvent.click(screen.getByRole('button', { name: 'Create account', exact: true }))
    await userEvent.click(await screen.findByRole('button', { name: 'Resend verification code' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('Email rate limit exceeded')
    expect(screen.queryByRole('heading', { name: 'Verify your e-mail' })).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Resend verification code' })).toBeEnabled()
  })

  it('shows Supabase resend errors and clears the resend loading state', async () => {
    supabaseMock.auth.resend.mockResolvedValue({
      error: { message: 'Email rate limit exceeded' },
    })
    renderAuth('/verify-email?email=student%40example.com')
    await userEvent.click(await screen.findByRole('button', { name: 'Resend verification code' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('Email rate limit exceeded')
    expect(screen.getByRole('button', { name: 'Resend verification code' })).toBeEnabled()
    expect(supabaseMock.auth.resend).toHaveBeenCalledWith({
      type: 'signup',
      email: 'student@example.com',
    })
  })

  it('clears and rejects a signup session when email confirmation is disabled', async () => {
    supabaseMock.auth.signUp.mockResolvedValue({
      data: {
        session: { access_token: 'unverified-token' },
        user: { id: 'student-1', email: 'student@example.com' },
      },
      error: null,
    })
    renderAuth('/login')
    await userEvent.click(await screen.findByRole('button', { name: 'Create account' }))
    await userEvent.type(screen.getByLabelText('Full name'), 'Student Name')
    await userEvent.type(screen.getByLabelText('E-mail'), 'student@example.com')
    await userEvent.type(screen.getByLabelText('Password'), 'secure-pass')
    await userEvent.click(screen.getByRole('button', { name: 'Create account', exact: true }))

    expect(await screen.findByRole('alert')).toHaveTextContent(/email OTP confirmation is not enabled/i)
    expect(supabaseMock.auth.signOut).toHaveBeenCalledWith({ scope: 'local' })
    expect(screen.queryByRole('heading', { name: 'Home' })).not.toBeInTheDocument()
  })

  it('rejects OTP values that are not exactly six digits', async () => {
    renderAuth('/verify-email?email=student%40example.com')
    await userEvent.type(await screen.findByLabelText('Verification code'), '12345')
    await userEvent.click(screen.getByRole('button', { name: 'Verify e-mail' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('Enter the 6-digit code from your e-mail.')
    expect(supabaseMock.auth.verifyOtp).not.toHaveBeenCalled()
  })

  it('requests a password-reset link with the app reset route as redirect', async () => {
    renderAuth('/forgot-password')
    await userEvent.type(await screen.findByLabelText('E-mail'), 'student@example.com')
    await userEvent.click(screen.getByRole('button', { name: 'Send reset link' }))

    expect(await screen.findByRole('status')).toHaveTextContent(/password reset link is on its way/i)
    expect(supabaseMock.auth.resetPasswordForEmail).toHaveBeenCalledWith(
      'student@example.com',
      { redirectTo: `${window.location.origin}/reset-password` },
    )
  })

  it('restores a recovery session and permits password reset', async () => {
    startRecoverySession({ restored: true })
    renderAuth('/reset-password')

    expect(await screen.findByLabelText('New password')).toBeInTheDocument()
    expect(supabaseMock.auth.updateUser).not.toHaveBeenCalled()
  })

  it('updates the password, clears the recovery session, redirects to login and allows sign-in', async () => {
    startRecoverySession()
    renderAuth('/reset-password')
    await userEvent.type(await screen.findByLabelText('New password'), 'secure-pass')
    await userEvent.type(screen.getByLabelText('Confirm new password'), 'secure-pass')
    await userEvent.click(screen.getByRole('button', { name: 'Update password' }))

    expect(await screen.findByRole('status')).toHaveTextContent(
      'Your password has been reset successfully. Please sign in with your new password.',
    )
    expect(supabaseMock.auth.updateUser).toHaveBeenCalledWith({ password: 'secure-pass' })
    expect(supabaseMock.auth.signOut).toHaveBeenCalledWith({ scope: 'local' })

    await userEvent.type(screen.getByLabelText('E-mail'), 'student@example.com')
    await userEvent.type(screen.getByLabelText('Password'), 'secure-pass')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByRole('heading', { name: 'Home' })).toBeInTheDocument()
  })

  it('requires matching passwords before updating the Supabase password', async () => {
    startRecoverySession()
    renderAuth('/reset-password')
    await userEvent.type(await screen.findByLabelText('New password'), 'secure-pass')
    await userEvent.type(screen.getByLabelText('Confirm new password'), 'different-pass')
    await userEvent.click(screen.getByRole('button', { name: 'Update password' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Passwords do not match.')
    expect(supabaseMock.auth.updateUser).not.toHaveBeenCalled()
  })

  it('shows a clear expired-link message and offers another reset email', async () => {
    startRecoverySession()
    supabaseMock.auth.updateUser.mockResolvedValue({
      error: { code: 'otp_expired', message: 'Token has expired or is invalid' },
    })
    renderAuth('/reset-password')
    await userEvent.type(await screen.findByLabelText('New password'), 'secure-pass')
    await userEvent.type(screen.getByLabelText('Confirm new password'), 'secure-pass')
    await userEvent.click(screen.getByRole('button', { name: 'Update password' }))

    expect(await screen.findByRole('alert')).toHaveTextContent(/invalid or expired/i)
    expect(screen.getByRole('link', { name: 'Request another reset email' })).toHaveAttribute('href', '/forgot-password')
    expect(supabaseMock.auth.signOut).toHaveBeenCalledWith({ scope: 'local' })
  })

  it('offers another reset email when no recovery session is present', async () => {
    renderAuth('/reset-password')
    expect(await screen.findByRole('alert')).toHaveTextContent(/invalid or expired/i)
    expect(screen.getByRole('link', { name: 'Request another reset email' })).toBeInTheDocument()
    expect(screen.queryByLabelText('New password')).not.toBeInTheDocument()
  })

  it('shows password update errors and restores the submit button', async () => {
    startRecoverySession()
    supabaseMock.auth.updateUser.mockResolvedValue({
      error: { code: 'weak_password', message: 'Password should be stronger' },
    })
    renderAuth('/reset-password')
    await userEvent.type(await screen.findByLabelText('New password'), 'secure-pass')
    await userEvent.type(screen.getByLabelText('Confirm new password'), 'secure-pass')
    await userEvent.click(screen.getByRole('button', { name: 'Update password' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('Password should be stronger')
    expect(screen.getByRole('button', { name: 'Update password' })).toBeEnabled()
    expect(supabaseMock.auth.signOut).not.toHaveBeenCalled()
  })

  it('does not redirect a stale recovery session away from login when cleanup fails', async () => {
    startRecoverySession()
    supabaseMock.auth.signOut.mockResolvedValue({ error: new Error('Local sign-out failed') })
    renderAuth('/reset-password')
    await userEvent.type(await screen.findByLabelText('New password'), 'secure-pass')
    await userEvent.type(screen.getByLabelText('Confirm new password'), 'secure-pass')
    await userEvent.click(screen.getByRole('button', { name: 'Update password' }))

    expect(await screen.findByRole('status')).toHaveTextContent(/password has been reset successfully/i)
    expect(screen.getByRole('alert')).toHaveTextContent(/Local sign-out failed/)
    expect(screen.getByRole('button', { name: 'Sign in' })).toBeInTheDocument()
  })

  it('clears local auth state and returns to login even if Supabase reports a logout error', async () => {
    supabaseMock.auth.getSession.mockResolvedValue({
      data: { session: { access_token: 'old-token', user: { id: 'student-1', email: 'student@example.com' } } },
    })
    supabaseMock.auth.signOut.mockResolvedValue({ error: new Error('Remote sign-out failed') })
    renderAuth('/')

    await screen.findByRole('heading', { name: 'Home' })
    await userEvent.click(screen.getByRole('button', { name: 'Log out test' }))

    expect(await screen.findByRole('button', { name: 'Sign in' })).toBeInTheDocument()
    expect(supabaseMock.auth.signOut).toHaveBeenCalledWith({ scope: 'local' })
    await waitFor(() => expect(screen.queryByRole('heading', { name: 'Home' })).not.toBeInTheDocument())
  })
})
