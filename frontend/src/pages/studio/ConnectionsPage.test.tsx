import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { Connection } from '../../api/types'

vi.mock('../../lib/usePermission', () => ({ usePermission: () => true }))

vi.mock('../../api/client', () => ({
  api: { get: vi.fn(), post: vi.fn(), patch: vi.fn(), delete: vi.fn(), stream: vi.fn() },
  ApiError: class extends Error {},
  apiErrorMessage: (error: unknown) =>
    error instanceof Error ? error.message : 'Something went wrong.',
}))

import { api } from '../../api/client'
import ConnectionsPage from './ConnectionsPage'

const BASE: Connection = {
  id: 'conn-1',
  kind: 'llm',
  name: 'Anthropic',
  provider: 'anthropic',
  url: '',
  secretHint: '1234',
  headerNames: [],
  createdAt: '2026-12-01T10:00:00Z',
  updatedAt: '2026-12-01T10:00:00Z',
}

const SERVER: Connection = {
  ...BASE,
  id: 'conn-2',
  kind: 'mcp',
  name: 'GitHub',
  provider: null,
  url: 'https://mcp.example.com/mcp',
  secretHint: '',
  headerNames: ['Authorization'],
}

function serve(connections: Connection[]) {
  vi.mocked(api.get).mockResolvedValue({ connections, nextCursor: null })
}

beforeEach(() => {
  vi.resetAllMocks()
})

describe('ConnectionsPage', () => {
  it('adds a model key without ever showing a saved one', async () => {
    serve([BASE])
    vi.mocked(api.post).mockResolvedValue({})
    const user = userEvent.setup()
    render(<ConnectionsPage />)

    const saved = await screen.findByRole('article', { name: 'Anthropic' })
    expect(within(saved).getByText('Ends in 1234')).toBeInTheDocument()

    const empty = screen.getByRole('article', { name: 'OpenAI' })
    await user.click(within(empty).getByRole('button', { name: 'Add key' }))
    const field = screen.getByLabelText('API key')
    expect(field).toHaveAttribute('type', 'password')
    await user.type(field, 'sk-new')
    await user.click(screen.getByRole('button', { name: 'Save key' }))

    await waitFor(() =>
      expect(api.post).toHaveBeenCalledWith('/connections', {
        kind: 'llm',
        provider: 'openai',
        apiKey: 'sk-new',
      }),
    )
  })

  it('edits a server and keeps its saved header by sending the mask back', async () => {
    serve([SERVER])
    vi.mocked(api.patch).mockResolvedValue({})
    const user = userEvent.setup()
    render(<ConnectionsPage />)

    const card = await screen.findByRole('article', { name: 'GitHub' })
    await user.click(within(card).getByRole('button', { name: 'Edit' }))
    expect(screen.getByLabelText('Headers')).toHaveValue('Authorization: ********')
    await user.click(screen.getByRole('button', { name: 'Save' }))

    await waitFor(() =>
      expect(api.patch).toHaveBeenCalledWith('/connections/conn-2', {
        name: 'GitHub',
        url: 'https://mcp.example.com/mcp',
        headers: { Authorization: '********' },
      }),
    )
  })

  it('asks before removing and shows why removal was refused', async () => {
    serve([SERVER])
    vi.mocked(api.delete).mockRejectedValue(new Error('A tool still uses this connection.'))
    const user = userEvent.setup()
    render(<ConnectionsPage />)

    const card = await screen.findByRole('article', { name: 'GitHub' })
    await user.click(within(card).getByRole('button', { name: 'Remove' }))
    expect(api.delete).not.toHaveBeenCalled()
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Remove' }))

    expect(await screen.findByText('A tool still uses this connection.')).toBeInTheDocument()
    expect(api.delete).toHaveBeenCalledWith('/connections/conn-2')
  })
})
