import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { AuthProvider } from '../auth/AuthContext'

vi.mock('../api/client', () => ({
  api: { get: vi.fn(), post: vi.fn(), patch: vi.fn(), delete: vi.fn(), stream: vi.fn() },
  ApiError: class extends Error {},
  setUnauthorizedHandler: vi.fn(),
  apiErrorMessage: (error: unknown) =>
    error instanceof Error ? error.message : 'Something went wrong.',
}))

import { api } from '../api/client'
import InvitePage from './InvitePage'

function renderInvite() {
  return render(
    <AuthProvider initialUser={null}>
      <MemoryRouter initialEntries={['/invite/tok']}>
        <Routes>
          <Route path="/invite/:token" element={<InvitePage />} />
          <Route path="/studio" element={<div>Studio home</div>} />
        </Routes>
      </MemoryRouter>
    </AuthProvider>,
  )
}

beforeEach(() => {
  vi.resetAllMocks()
})

describe('InvitePage', () => {
  it('names the workspace and role, then joins with a password', async () => {
    vi.mocked(api.get).mockResolvedValue({
      invite: { email: 'new@example.com', role: 'viewer', workspaceName: 'boss' },
    })
    vi.mocked(api.post).mockResolvedValue({
      user: { id: 'u2', email: 'new@example.com', role: 'viewer', workspaceName: 'boss' },
    })
    renderInvite()

    expect(await screen.findByRole('heading', { name: 'Join boss' })).toBeInTheDocument()
    expect(screen.getByText(/new@example.com/)).toBeInTheDocument()
    await userEvent.type(screen.getByLabelText('Password'), 'correct-horse-battery')
    await userEvent.click(screen.getByRole('button', { name: 'Join workspace' }))

    await waitFor(() => expect(screen.getByText('Studio home')).toBeInTheDocument())
    expect(api.post).toHaveBeenCalledWith('/invite-links/tok/accept', {
      password: 'correct-horse-battery',
    })
  })

  it('rejects a short password without calling the server', async () => {
    vi.mocked(api.get).mockResolvedValue({
      invite: { email: 'new@example.com', role: 'member', workspaceName: 'boss' },
    })
    renderInvite()
    await userEvent.type(await screen.findByLabelText('Password'), 'short')
    await userEvent.click(screen.getByRole('button', { name: 'Join workspace' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('at least 8')
    expect(api.post).not.toHaveBeenCalled()
  })

  it('shows one plain message for a link that does not work', async () => {
    vi.mocked(api.get).mockRejectedValue(new Error('nope'))
    renderInvite()
    expect(
      await screen.findByRole('heading', { name: 'This link does not work' }),
    ).toBeInTheDocument()
    expect(screen.queryByLabelText('Password')).not.toBeInTheDocument()
  })
})
