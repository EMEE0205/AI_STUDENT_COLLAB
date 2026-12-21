import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react'
import { configureApi, ApiError } from '../api/client'
import { students } from '../api/endpoints'

const configuredAuthMode = import.meta.env.VITE_AUTH_MODE

if (import.meta.env.PROD && configuredAuthMode !== 'supabase') {
  throw new Error('Production requires VITE_AUTH_MODE=supabase')
}

export const AUTH_MODE =
  configuredAuthMode === 'supabase' ? 'supabase' : 'dev'
const DEV_KEY = 'aceteamup.devUser'
const PASSWORD_RECOVERY_KEY = 'aceteamup.passwordRecovery'

const AuthContext = createContext(null)

function readPasswordRecoverySession() {
  try {
    return typeof window !== 'undefined' && window.sessionStorage.getItem(PASSWORD_RECOVERY_KEY) === '1'
  } catch {
    return false
  }
}

function savePasswordRecoverySession(active) {
  try {
    if (typeof window === 'undefined') return
    if (active) window.sessionStorage.setItem(PASSWORD_RECOVERY_KEY, '1')
    else window.sessionStorage.removeItem(PASSWORD_RECOVERY_KEY)
  } catch {
    /* session storage unavailable: recovery state remains in memory */
  }
}

function readDevUser() {
  try {
    return JSON.parse(localStorage.getItem(DEV_KEY) || 'null')
  } catch {
    return null
  }
}
function saveDevUser(user) {
  try {
    if (user) localStorage.setItem(DEV_KEY, JSON.stringify(user))
    else localStorage.removeItem(DEV_KEY)
  } catch {
    /* storage unavailable: the session just will not survive a reload */
  }
}

function isExistingAccountSignupError(error) {
  return error?.code === 'user_already_exists' ||
    error?.code === 'email_exists' ||
    /user already registered/i.test(error?.message || '')
}

export function AuthProvider({ children }) {
  // status: loading | anonymous | ready
  const [status, setStatus] = useState('loading')
  const [identity, setIdentity] = useState(null) // { id, email }
  const [profile, setProfile] = useState(null) // null until the profile exists
  const [recoverySession, setRecoverySession] = useState(
    () => AUTH_MODE === 'supabase' && readPasswordRecoverySession(),
  )
  const identityRef = useRef(null)
  const sessionRef = useRef(null) // supabase session

  const loadProfile = useCallback(async () => {
    try {
      const me = await students.me()
      setProfile(me)
      return me
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) {
        setProfile(null) // signed in, but no profile yet: onboarding
        return null
      }
      throw err
    }
  }, [])

  const logout = useCallback(async () => {
    let signOutError
    if (AUTH_MODE === 'supabase') {
      try {
        const { supabase } = await import('./supabaseClient')
        const { error } = await supabase.auth.signOut({ scope: 'local' })
        if (error) signOutError = error
      } catch (error) {
        signOutError = error
      }
    }
    if (!signOutError) {
      savePasswordRecoverySession(false)
      setRecoverySession(false)
    }
    saveDevUser(null)
    identityRef.current = null
    sessionRef.current = null
    setIdentity(null)
    setProfile(null)
    setStatus('anonymous')
    if (signOutError) {
      throw new Error(`Could not clear the Supabase session: ${signOutError.message || signOutError}`)
    }
  }, [])

  // tell the API client how to identify the student
  useEffect(() => {
    configureApi({
      headers: async () => {
        const who = identityRef.current
        if (!who) return {}
        if (AUTH_MODE === 'dev') {
          return { 'X-User-Id': who.id, ...(who.email ? { 'X-User-Email': who.email } : {}) }
        }
        return sessionRef.current ? { Authorization: `Bearer ${sessionRef.current.access_token}` } : {}
      },
      unauthorized: () => logout(),
    })
  }, [logout])

  const startSession = useCallback(
    async (who) => {
      identityRef.current = who
      setIdentity(who)
      try {
        await loadProfile()
        setStatus('ready')
      } catch (err) {
        if (!(err instanceof ApiError && err.status === 401)) {
          setStatus('ready') // keep the app usable; pages show their own error
        }
      }
    },
    [loadProfile],
  )

  // restore a previous session when the app opens
  useEffect(() => {
    let cancelled = false
    let unsubscribe = () => {}
    async function restore() {
      if (AUTH_MODE === 'dev') {
        const saved = readDevUser()
        if (saved) await startSession(saved)
        else setStatus('anonymous')
        return
      }
      try {
        const { supabase } = await import('./supabaseClient')
        let isRecoverySession = readPasswordRecoverySession()
        const { data: sub } = supabase.auth.onAuthStateChange((event, session) => {
          sessionRef.current = session
          if (event === 'PASSWORD_RECOVERY') {
            isRecoverySession = true
            savePasswordRecoverySession(true)
            setRecoverySession(true)
            identityRef.current = null
            setIdentity(null)
            setProfile(null)
            setStatus('anonymous')
            return
          }
          if (!session) {
            isRecoverySession = false
            savePasswordRecoverySession(false)
            setRecoverySession(false)
            identityRef.current = null
            setIdentity(null)
            setProfile(null)
            setStatus('anonymous')
          }
        })
        unsubscribe = () => sub.subscription.unsubscribe()
        const { data } = await supabase.auth.getSession()
        if (cancelled) return
        if (data.session) {
          sessionRef.current = data.session
          if (isRecoverySession || readPasswordRecoverySession()) {
            savePasswordRecoverySession(true)
            setRecoverySession(true)
            identityRef.current = null
            setIdentity(null)
            setProfile(null)
            setStatus('anonymous')
          } else {
            savePasswordRecoverySession(false)
            setRecoverySession(false)
            await startSession({ id: data.session.user.id, email: data.session.user.email })
          }
        } else {
          savePasswordRecoverySession(false)
          setRecoverySession(false)
          setStatus('anonymous')
        }
      } catch {
        setStatus('anonymous')
      }
    }
    restore()
    return () => {
      cancelled = true
      unsubscribe()
    }
  }, [startSession])

  const loginDev = useCallback(
    async (user) => {
      if (AUTH_MODE !== 'dev') {
        throw new Error('Development login is disabled in production')
      }

      saveDevUser(user)
      await startSession(user)
    },
    [startSession],
  )

  const signInSupabase = useCallback(
    async (email, password) => {
      const { supabase } = await import('./supabaseClient')
      const { data, error } = await supabase.auth.signInWithPassword({ email, password })
      if (error) {
        const authError = new Error(error.message)
        authError.code = error.code
        throw authError
      }
      savePasswordRecoverySession(false)
      setRecoverySession(false)
      sessionRef.current = data.session
      await startSession({ id: data.user.id, email: data.user.email })
    },
    [startSession],
  )

  const signUpSupabase = useCallback(
    async (name, email, password) => {
      const { supabase } = await import('./supabaseClient')
      const { data, error } = await supabase.auth.signUp({
        email,
        password,
        options: { data: { name } },
      })
      if (error) {
        if (isExistingAccountSignupError(error)) return { status: 'existing_account' }
        throw new Error(error.message)
      }
      if (data.session) {
        sessionRef.current = null
        identityRef.current = null
        setIdentity(null)
        setProfile(null)
        setStatus('anonymous')
        try {
          const { error: signOutError } = await supabase.auth.signOut({ scope: 'local' })
          if (signOutError) throw signOutError
        } catch (signOutError) {
          throw new Error(`Could not clear the unverified Supabase session: ${signOutError.message || signOutError}`)
        }
        throw new Error('Email OTP confirmation is not enabled. Enable email confirmations in Supabase before allowing sign-up.')
      }
      if (!data.user) {
        throw new Error('Supabase did not return a signup user. Please try again.')
      }
      if (Array.isArray(data.user.identities) && data.user.identities.length === 0) {
        return { status: 'existing_confirmed_account' }
      }
      return { status: 'verification_required' }
    },
    [],
  )

  const resendSignupOtpSupabase = useCallback(async (email) => {
    const { supabase } = await import('./supabaseClient')
    const { error } = await supabase.auth.resend({
      type: 'signup',
      email: email.trim().toLowerCase(),
    })
    if (error) throw new Error(error.message)
  }, [])

  const verifyEmailOtpSupabase = useCallback(
    async (email, token) => {
      const { supabase } = await import('./supabaseClient')
      const { data, error } = await supabase.auth.verifyOtp({ email, token, type: 'email' })
      if (error) throw new Error(error.message)
      if (!data.session || !data.user) {
        throw new Error('Email verification did not create an authenticated session. Please try again.')
      }
      sessionRef.current = data.session
      await startSession({
        id: data.user.id,
        email: data.user.email,
        name: data.user.user_metadata?.name,
      })
    },
    [startSession],
  )

  const requestPasswordResetSupabase = useCallback(
    async (email) => {
      const { supabase } = await import('./supabaseClient')
      const redirectTo = new URL('/reset-password', window.location.origin).toString()
      const { error } = await supabase.auth.resetPasswordForEmail(email, { redirectTo })
      if (error) throw new Error(error.message)
    },
    [],
  )

  const updatePasswordSupabase = useCallback(
    async (password) => {
      const { supabase } = await import('./supabaseClient')
      const { error } = await supabase.auth.updateUser({ password })
      if (error) {
        const authError = new Error(error.message)
        authError.code = error.code
        throw authError
      }
    },
    [],
  )

  const value = useMemo(
    () => ({
      mode: AUTH_MODE,
      status,
      identity,
      profile,
      recoverySession,
      setProfile,
      refreshProfile: loadProfile,
      loginDev,
      signInSupabase,
      signUpSupabase,
      resendSignupOtpSupabase,
      verifyEmailOtpSupabase,
      requestPasswordResetSupabase,
      updatePasswordSupabase,
      logout,
    }),
    [
      status,
      identity,
      profile,
      recoverySession,
      loadProfile,
      loginDev,
      signInSupabase,
      signUpSupabase,
      resendSignupOtpSupabase,
      verifyEmailOtpSupabase,
      requestPasswordResetSupabase,
      updatePasswordSupabase,
      logout,
    ],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside <AuthProvider>')
  return ctx
}
