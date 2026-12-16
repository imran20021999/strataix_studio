import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { User } from '../../api/types'
import { AuthProvider } from '../../auth/AuthContext'

vi.mock('../../api/client', () => ({
  api: { get: vi.fn(), post: vi.fn(), patch: vi.fn(), delete: vi.fn(), stream: vi.fn() },
  ApiError: class extends Error {},
  setUnauthorizedHandler: vi.fn(),
  apiErrorMessage: (error: unknown) =>
    error instanceof Error ? error.message : 'Something went wrong.',
}))

import { api } from '../../api/client'
import MembersPage from './MembersPage'

const ME: User = { id: 'm1', email: 'boss@example.com', role: 'owner', workspaceName: 'boss' }
const MEMBERS = [
  { id: 'm1', email: 'boss@example.com', role: 'owner', createdAt: '2026-12-01T10:00:00Z' },
  { id: 'm2', email: 'maker@example.com', role: 'member', createdAt: '2026-12-02T10:00:00Z' },
]
const INVITES = [
  {
    id: 'i1',
    email: 'later@example.com',
    role: 'viewer',
    createdAt: '2026-12-03T10:00:00Z',
    expiresAt: '2026-12-10T10:00:00Z',
  },
]

function serve() {
  vi.mocked(api.get).mockImplementation(async (path: string) =>
    path === '/members' ? { members: MEMBERS } : { invites: INVITES },
  )
}

function renderPage() {
  return render(
    <AuthProvider initialUser={ME}>
      <MemoryRouter>
        <MembersPage />
      </MemoryRouter>
    </AuthProvider>,
  )
}

beforeEach(() => {
  vi.resetAllMocks()
  serve()
})

describe('MembersPage', () => {
  it('lists people and pending invites, and cannot remove yourself', async () => {
    renderPage()
    expect(await screen.findByText('maker@example.com')).toBeInTheDocument()
    expect(screen.getByText('later@example.com')).toBeInTheDocument()
    expect(screen.getAllByRole('button', { name: 'Remove' })).toHaveLength(1)
  })

  it('changes a role through the API', async () => {
    vi.mocked(api.patch).mockResolvedValue({})
    renderPage()
    const select = await screen.findByLabelText('Role for maker@example.com')
    await userEvent.selectOptions(select, 'viewer')
    expect(api.patch).toHaveBeenCalledWith('/members/m2', { role: 'viewer' })
  })

  it('shows an invite link once and clears the field', async () => {
    vi.mocked(api.post).mockResolvedValue({
      invite: { ...INVITES[0], email: 'new@example.com', token: 'abc123' },
    })
    renderPage()
    await userEvent.type(await screen.findByLabelText('Email'), 'new@example.com')
    await userEvent.click(screen.getByRole('button', { name: 'Create invite link' }))

    expect(api.post).toHaveBeenCalledWith('/invites', { email: 'new@example.com', role: 'member' })
    const status = await screen.findByRole('status')
    expect(within(status).getByText(`${window.location.origin}/invite/abc123`)).toBeInTheDocument()
    expect(screen.getByLabelText('Email')).toHaveValue('')
  })

  it('asks before removing a member and revokes an invite', async () => {
    vi.mocked(api.delete).mockResolvedValue(undefined)
    renderPage()
    await userEvent.click(await screen.findByRole('button', { name: 'Remove' }))
    await userEvent.click(screen.getByRole('button', { name: 'Remove member' }))
    await waitFor(() => expect(api.delete).toHaveBeenCalledWith('/members/m2'))

    await userEvent.click(screen.getByRole('button', { name: 'Revoke' }))
    await waitFor(() => expect(api.delete).toHaveBeenCalledWith('/invites/i1'))
  })

  it('shows a server refusal such as the last owner rule', async () => {
    vi.mocked(api.patch).mockRejectedValue(new Error('A workspace needs at least one owner.'))
    renderPage()
    await userEvent.selectOptions(
      await screen.findByLabelText('Role for boss@example.com'),
      'viewer',
    )
    expect(await screen.findByRole('alert')).toHaveTextContent('at least one owner')
  })
})
