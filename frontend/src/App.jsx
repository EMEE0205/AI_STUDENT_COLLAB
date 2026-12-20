import { Navigate, Outlet, Route, Routes } from 'react-router-dom'
import { useAuth } from './auth/AuthContext'
import Layout from './components/Layout'
import { Spinner } from './components/ui'
import { ForgotPassword, ResetPassword, VerifyEmail } from './pages/AuthPages'
import Browse from './pages/Browse'
import Connections from './pages/Connections'
import Dashboard from './pages/Dashboard'
import Finder from './pages/Finder'
import Invitations from './pages/Invitations'
import Login from './pages/Login'
import Messages from './pages/Messages'
import MyTeams from './pages/MyTeams'
import Notifications from './pages/Notifications'
import ProfileForm from './pages/ProfileForm'
import Recommended from './pages/Recommended'
import StudentProfile from './pages/StudentProfile'
import TeamNew from './pages/TeamNew'
import Workspace from './pages/Workspace'

function RequireAuth() {
  const { status } = useAuth()
  if (status === 'loading') return <div className="max-w-md mx-auto p-8"><Spinner /></div>
  if (status === 'anonymous') return <Navigate to="/login" replace />
  return <Outlet />
}

function RequireProfile() {
  const { profile } = useAuth()
  return profile ? <Outlet /> : <Navigate to="/onboarding" replace />
}

function Onboarding() {
  const { profile } = useAuth()
  if (profile) return <Navigate to="/" replace />
  return (
    <div className="max-w-3xl mx-auto px-4 sm:px-6 py-8">
      <ProfileForm mode="create" />
    </div>
  )
}

function NotFoundPage() {
  return (
    <div className="max-w-md mx-auto py-16 text-center">
      <h1>Page not found</h1>
      <p className="text-ink-soft mt-2">Check the address, or go back to the home page.</p>
      <a className="btn-primary mt-5" href="/">Go to home</a>
    </div>
  )
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/verify-email" element={<VerifyEmail />} />
      <Route path="/forgot-password" element={<ForgotPassword />} />
      <Route path="/reset-password" element={<ResetPassword />} />
      <Route element={<RequireAuth />}>
        <Route path="/onboarding" element={<Onboarding />} />
        <Route element={<RequireProfile />}>
          <Route element={<Layout />}>
            <Route index element={<Dashboard />} />
            <Route path="profile" element={<ProfileForm mode="edit" />} />
            <Route path="finder" element={<Finder />} />
            <Route path="recommended" element={<Recommended />} />
            <Route path="browse" element={<Browse />} />
            <Route path="connections" element={<Connections />} />
            <Route path="messages" element={<Messages />} />
            <Route path="teams" element={<MyTeams />} />
            <Route path="teams/new" element={<TeamNew />} />
            <Route path="teams/:id" element={<Workspace />} />
            <Route path="invitations" element={<Invitations />} />
            <Route path="notifications" element={<Notifications />} />
            <Route path="students/:id" element={<StudentProfile />} />
            <Route path="*" element={<NotFoundPage />} />
          </Route>
        </Route>
      </Route>
    </Routes>
  )
}
