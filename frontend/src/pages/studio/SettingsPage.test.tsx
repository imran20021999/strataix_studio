import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { Role, User, Workspace } from '../../api/types'
import { AuthProvider } from '../../auth/AuthContext'

vi.mock('../../api/client', () => ({
  api: { get: vi.fn(), post: vi.fn(), patch: vi.fn(), delete: vi.fn(), stream: vi.fn() },
  ApiError: class extends Error {},
  setUnauthorizedHandler: vi.fn(),
  apiErrorMessage: (error: unknown) =>
    error instanceof Error ? error.message : 'Something went wrong.',
}))

import { api } from '../../api/client'
import SettingsPage from './SettingsPage'

const WORKSPACE: Workspace = {
  name: 'boss',
  maxConcurrentRuns: 5,
  memberCount: 3,
  limits: { steps: 25, seconds: 300, tokens: 100000 },
}

function renderAs(role: Role) {
  const user: User = { id: 'u1', email: 'a@example.com', role, workspaceName: 'boss' }
  return render(
    <AuthProvider initialUser={user}>
      <MemoryRouter>
        <SettingsPage />
      </MemoryRouter>
    </AuthProvider>,
  )
}

beforeEach(() => {
  vi.resetAllMocks()
  vi.mocked(api.get).mockImplementation(async (path: string) =>
    path === '/workspace' ? { workspace: WORKSPACE } : { user: {} },
  )
})

describe('SettingsPage', () => {
  it('shows the account, workspace and run limits', async () => {
    renderAs('viewer')
    expect(await screen.findByText('Run limits')).toBeInTheDocument()
    expect(screen.getByText('a@example.com')).toBeInTheDocument()
    expect(screen.getByText('100,000')).toBeInTheDocument()
    expect(screen.getByText('300')).toBeInTheDocument()
  })

  it('refuses a short new password without calling the server', async () => {
    renderAs('member')
    await userEvent.type(await screen.findByLabelText('Current password'), 'old-password-1')
    await userEvent.type(screen.getByLabelText('New password'), 'short')
    await userEvent.click(screen.getByRole('button', { name: 'Change password' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('at least 8')
    expect(api.post).not.toHaveBeenCalled()
  })

  it('changes the password, clears the fields and says other devices were signed out', async () => {
    vi.mocked(api.post).mockResolvedValue(undefined)
    renderAs('member')
    await userEvent.type(await screen.findByLabelText('Current password'), 'old-password-1')
    await userEvent.type(screen.getByLabelText('New password'), 'new-password-22')
    await userEvent.click(screen.getByRole('button', { name: 'Change password' }))

    await waitFor(() =>
      expect(api.post).toHaveBeenCalledWith('/account/password', {
        currentPassword: 'old-password-1',
        newPassword: 'new-password-22',
      }),
    )
    expect(await screen.findByRole('status')).toHaveTextContent('other devices were signed out')
    expect(screen.getByLabelText('Current password')).toHaveValue('')
  })

  it('shows the server message when the current password is wrong', async () => {
    vi.mocked(api.post).mockRejectedValue(new Error('The current password is not right.'))
    renderAs('member')
    await userEvent.type(await screen.findByLabelText('Current password'), 'nope-nope-1')
    await userEvent.type(screen.getByLabelText('New password'), 'new-password-22')
    await userEvent.click(screen.getByRole('button', { name: 'Change password' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('not right')
  })

  it('signs out other devices', async () => {
    vi.mocked(api.post).mockResolvedValue(undefined)
    renderAs('viewer')
    await userEvent.click(await screen.findByRole('button', { name: 'Sign out other devices' }))
    expect(api.post).toHaveBeenCalledWith('/account/sessions/revoke-others')
    expect(await screen.findByText('Signed out everywhere else.')).toBeInTheDocument()
  })

  it('lets an owner rename the workspace and refreshes the signed-in user', async () => {
    vi.mocked(api.patch).mockResolvedValue({ workspace: { ...WORKSPACE, name: 'Acme' } })
    renderAs('owner')
    const field = await screen.findByLabelText('Workspace name')
    await userEvent.clear(field)
    await userEvent.type(field, 'Acme')
    await userEvent.click(screen.getByRole('button', { name: 'Save name' }))

    await waitFor(() => expect(api.patch).toHaveBeenCalledWith('/workspace', { name: 'Acme' }))
    await waitFor(() => expect(api.get).toHaveBeenCalledWith('/auth/me'))
  })

  it('shows the workspace name read-only to members and viewers', async () => {
    renderAs('member')
    await screen.findByText('Run limits')
    expect(screen.queryByLabelText('Workspace name')).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Save name' })).not.toBeInTheDocument()
    expect(screen.getByText('boss')).toBeInTheDocument()
  })
})
