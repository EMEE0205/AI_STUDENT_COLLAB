import { useEffect, useState } from 'react'
import { NavLink, Link, Outlet, useLocation } from 'react-router-dom'
import { Bell, Home, Search, Users, Mail, UserRound, LogOut, MessageSquare, UserRoundPlus } from 'lucide-react'
import { useAuth } from '../auth/AuthContext'
import { chats, connections, invitations, notifications } from '../api/endpoints'
import { useToast } from './Toast'
import AgentPanel from './AgentPanel'

const NAV = [
  { to: '/', label: 'Home', icon: Home, end: true },
  { to: '/finder', label: 'Team Finder', icon: Search },
  { to: '/teams', label: 'My teams', icon: Users },
  { to: '/connections', label: 'Connections', icon: UserRoundPlus, badge: 'connections' },
  { to: '/messages', label: 'Messages', icon: MessageSquare, badge: 'messages' },
  { to: '/invitations', label: 'Invitations', icon: Mail, badge: 'invites' },
  { to: '/profile', label: 'Profile', icon: UserRound },
]

function useBadges() {
  const { profile } = useAuth()
  const [badges, setBadges] = useState({ invites: 0, connections: 0, messages: 0, unread: 0 })
  const location = useLocation()
  useEffect(() => {
    let cancelled = false
    const load = async () => {
      try {
        const [inbox, requests, conversations, notes] = await Promise.all([
          invitations.list('inbox', 'pending'),
          connections.list('pending'),
          chats.list(),
          notifications.list({ unread_only: true, limit: 1 }),
        ])
        if (!cancelled) setBadges({
          invites: inbox.length,
          connections: requests.filter((request) => String(request.addressee_id) === String(profile.id)).length,
          messages: conversations.reduce((sum, conversation) => sum + conversation.unread_count, 0),
          unread: notes.unread_count,
        })
      } catch {
        /* badges are a convenience: stay quiet if they cannot load */
      }
    }
    load()
    const timer = setInterval(load, 45000)
    return () => {
      cancelled = true
      clearInterval(timer)
    }
  }, [location.pathname, profile.id])
  return badges
}

function Badge({ count, label }) {
  if (!count) return null
  return (
    <span className="ml-auto min-w-[1.5rem] h-6 px-1.5 rounded-full bg-brand-600 text-white text-xs font-semibold inline-flex items-center justify-center"
          aria-label={`${count} ${label}`}>
      {count}
    </span>
  )
}

export default function Layout() {
  const { profile, logout } = useAuth()
  const toast = useToast()
  const badges = useBadges()
  const [agentOpen, setAgentOpen] = useState(false)

  async function handleLogout() {
    try {
      await logout()
    } catch (error) {
      toast.error(error instanceof Error ? error.message : 'Could not log out cleanly.')
    }
  }

  return (
    <div className="min-h-screen md:flex">
      {/* desktop sidebar */}
      <aside className="hidden md:flex md:flex-col w-64 shrink-0 bg-white border-r border-brand-100 sticky top-0 h-screen p-4">
        <Link to="/" className="flex items-center gap-2 px-2 py-3 mb-4 no-underline">
          <img src="/favicon.svg" alt="" width="32" height="32" />
          <span className="text-lg font-bold text-brand-900">ACE TeamUp</span>
        </Link>
        <nav aria-label="Main" className="flex flex-col gap-1">
          {NAV.map(({ to, label, icon: Icon, end, badge }) => (
            <NavLink key={to} to={to} end={end}
                     className={({ isActive }) => `flex items-center gap-3 min-h-[44px] px-3 rounded-xl no-underline font-medium ${
                       isActive ? 'bg-brand-100 text-brand-800' : 'text-ink hover:bg-brand-50'}`}>
              <Icon size={20} aria-hidden="true" />
              {label}
              {badge === 'invites' && <Badge count={badges.invites} label="pending invitations" />}
              {badge === 'connections' && <Badge count={badges.connections} label="connection requests" />}
              {badge === 'messages' && <Badge count={badges.messages} label="unread messages" />}
            </NavLink>
          ))}
        </nav>
        <div className="mt-auto text-xs text-ink-soft px-2">
          Proposed design inspired by ACE&apos;s visual style. Not official ACE UI.
        </div>
      </aside>

      <div className="flex-1 min-w-0 flex flex-col">
        <header className="sticky top-0 z-30 bg-white/90 backdrop-blur border-b border-brand-100">
          <div className="max-w-6xl mx-auto px-4 sm:px-6 h-16 flex items-center gap-3">
            <Link to="/" className="md:hidden flex items-center gap-2 no-underline">
              <img src="/favicon.svg" alt="" width="28" height="28" />
              <span className="font-bold text-brand-900">ACE TeamUp</span>
            </Link>
            <div className="ml-auto flex items-center gap-1">
              <Link to="/notifications" className="relative btn-ghost !px-3" aria-label={`Notifications${badges.unread ? `, ${badges.unread} unread` : ''}`}>
                <Bell size={20} aria-hidden="true" />
                {badges.unread > 0 && (
                  <span className="absolute top-1.5 right-1.5 min-w-[1.25rem] h-5 px-1 rounded-full bg-red-600 text-white text-xs font-semibold inline-flex items-center justify-center">
                    {badges.unread}
                  </span>
                )}
              </Link>
              <span className="hidden sm:block text-sm font-medium px-2 max-w-[10rem] truncate">{profile?.name}</span>
              <button className="btn-ghost !px-3" onClick={handleLogout} aria-label="Log out">
                <LogOut size={20} aria-hidden="true" />
                <span className="hidden sm:inline">Log out</span>
              </button>
            </div>
          </div>
        </header>

        <main className="flex-1 max-w-6xl w-full mx-auto px-4 sm:px-6 py-6 pb-44 md:pb-36">
          <Outlet />
        </main>
      </div>

      <AgentPanel open={agentOpen} onOpenChange={setAgentOpen} />

      {/* mobile bottom tab bar */}
      <nav aria-label="Main" className="md:hidden fixed bottom-0 inset-x-0 z-40 bg-white border-t border-brand-100 grid grid-cols-7">
        {NAV.map(({ to, label, icon: Icon, end, badge }) => (
          <NavLink key={to} to={to} end={end}
                   className={({ isActive }) => `relative flex flex-col items-center justify-center gap-0.5 min-h-[60px] text-xs no-underline font-medium ${
                     isActive ? 'text-brand-700' : 'text-ink-soft'}`}>
            {({ isActive }) => (
              <>
                <span className={`px-4 py-1 rounded-full ${isActive ? 'bg-brand-100' : ''}`}><Icon size={22} aria-hidden="true" /></span>
                {label === 'Team Finder' ? 'Finder' : label === 'My teams' ? 'Teams' : label}
                {badge === 'invites' && badges.invites > 0 && (
                  <span className="absolute top-1 right-[22%] min-w-[1.25rem] h-5 px-1 rounded-full bg-brand-600 text-white text-xs inline-flex items-center justify-center"
                        aria-label={`${badges.invites} pending invitations`}>{badges.invites}</span>
                )}
                {badge === 'connections' && badges.connections > 0 && (
                  <span className="absolute top-1 right-[22%] min-w-[1.25rem] h-5 px-1 rounded-full bg-brand-600 text-white text-xs inline-flex items-center justify-center"
                        aria-label={`${badges.connections} connection requests`}>{badges.connections}</span>
                )}
                {badge === 'messages' && badges.messages > 0 && (
                  <span className="absolute top-1 right-[22%] min-w-[1.25rem] h-5 px-1 rounded-full bg-brand-600 text-white text-xs inline-flex items-center justify-center"
                        aria-label={`${badges.messages} unread messages`}>{badges.messages}</span>
                )}
              </>
            )}
          </NavLink>
        ))}
      </nav>
    </div>
  )
}
