import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { Role, User } from '../../api/types'
import { AuthProvider } from '../../auth/AuthContext'

vi.mock('../../api/client', () => ({
  api: { get: vi.fn(), post: vi.fn(), patch: vi.fn(), delete: vi.fn(), stream: vi.fn() },
  ApiError: class extends Error {},
  setUnauthorizedHandler: vi.fn(),
  apiErrorMessage: (error: unknown) =>
    error instanceof Error ? error.message : 'Something went wrong.',
}))

import { api } from '../../api/client'
import AgentsPage from './AgentsPage'
import ConnectionsPage from './ConnectionsPage'
import OverviewPage from './OverviewPage'
import ToolsPage from './ToolsPage'

function as(role: Role, page: React.ReactNode) {
  const user: User = { id: 'u1', email: 'a@example.com', role, workspaceName: 'a' }
  return render(
    <AuthProvider initialUser={user}>
      <MemoryRouter>{page}</MemoryRouter>
    </AuthProvider>,
  )
}

beforeEach(() => {
  vi.resetAllMocks()
  vi.mocked(api.get).mockResolvedValue({
    agents: [],
    tools: [],
    connections: [],
    nextCursor: null,
  })
})

describe('role-aware pages', () => {
  it('shows a viewer the agent list without the create buttons', async () => {
    as('viewer', <AgentsPage />)
    await screen.findByText('No agents yet')
    expect(screen.queryByRole('button', { name: /new agent/i })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /first agent/i })).not.toBeInTheDocument()
  })

  it('shows a member the create buttons', async () => {
    as('member', <ToolsPage />)
    await screen.findByText('No tools yet')
    expect(screen.getByRole('button', { name: /new tool/i })).toBeInTheDocument()
  })

  it('hides connection changes from members but not from owners', async () => {
    const { unmount } = as('member', <ConnectionsPage />)
    await screen.findByText('Model keys')
    expect(screen.queryByRole('button', { name: /add mcp server/i })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /add key/i })).not.toBeInTheDocument()
    unmount()

    as('owner', <ConnectionsPage />)
    expect(await screen.findByRole('button', { name: /add mcp server/i })).toBeInTheDocument()
  })
})

describe('overview', () => {
  it('offers new agents to builders only', async () => {
    const { unmount } = as('viewer', <OverviewPage />)
    await screen.findByText('Your workspace')
    expect(screen.queryByRole('link', { name: /new agent/i })).not.toBeInTheDocument()
    unmount()

    as('member', <OverviewPage />)
    expect(await screen.findByRole('link', { name: /new agent/i })).toBeInTheDocument()
  })
})
