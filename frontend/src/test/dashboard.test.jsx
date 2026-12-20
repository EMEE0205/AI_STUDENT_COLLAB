import { render, screen, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { vi } from 'vitest'
import Dashboard from '../pages/Dashboard'
import Layout from '../components/Layout'
import { ToastProvider } from '../components/Toast'

vi.mock('../auth/AuthContext', () => ({
  useAuth: () => ({ profile: { id: 'student-1', name: 'Arjun' }, logout: () => {} }),
}))

vi.mock('../api/endpoints', () => ({
  chats: { list: async () => [] },
  connections: { list: async () => [] },
  invitations: { list: async () => [] },
  notifications: { list: async () => ({ unread_count: 0 }) },
  teams: { mine: async () => [], get: async () => ({}) },
}))

vi.mock('../components/AgentPanel', () => ({
  default: () => null,
}))

it('shows only the Find teammates action in the Home page hero', async () => {
  render(
    <ToastProvider>
      <MemoryRouter initialEntries={['/']}>
        <Routes>
          <Route path="/" element={<Layout />}>
            <Route index element={<Dashboard />} />
          </Route>
        </Routes>
      </MemoryRouter>
    </ToastProvider>,
  )

  const heading = await screen.findByRole('heading', { name: /Hi Arjun, who is on your team/ })
  const hero = heading.closest('section')
  expect(within(hero).getAllByRole('link')).toHaveLength(1)
  expect(within(hero).getByRole('link', { name: 'Find teammates' })).toHaveAttribute('href', '/finder')
  expect(within(hero).queryByText('Ask SKYE')).not.toBeInTheDocument()
})
