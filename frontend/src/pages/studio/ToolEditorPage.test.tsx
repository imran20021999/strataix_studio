import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, RouterProvider } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { CustomTool } from '../../api/types'

vi.mock('../../lib/usePermission', () => ({ usePermission: () => true }))

vi.mock('../../api/client', () => {
  class ApiError extends Error {
    code: string
    fields?: Record<string, string>
    constructor(code: string, message: string, fields?: Record<string, string>) {
      super(message)
      this.code = code
      this.fields = fields
    }
  }
  return {
    ApiError,
    api: { get: vi.fn(), post: vi.fn(), patch: vi.fn(), delete: vi.fn(), stream: vi.fn() },
    apiErrorMessage: (error: unknown) =>
      error instanceof Error ? error.message : 'Something went wrong.',
  }
})

import { ApiError, api } from '../../api/client'
import ToolEditorPage from './ToolEditorPage'

// The mock below takes (code, message, fields); the real class takes an HTTP status and body.
const FieldError = ApiError as unknown as new (
  code: string,
  message: string,
  fields: Record<string, string>,
) => Error

const TOOL: CustomTool = {
  id: 'tool-1',
  kind: 'http',
  name: 'order_status',
  description: 'Look up an order.',
  urlTemplate: 'https://api.example.com/orders/{order_id}',
  parameters: [{ name: 'order_id', type: 'string', description: 'Order id', required: true }],
  method: 'GET',
  headers: {},
  body: {},
  version: 3,
  createdAt: '2026-12-01T10:00:00Z',
  updatedAt: '2026-12-01T10:00:00Z',
}

function renderEditor(path: string) {
  const router = createMemoryRouter(
    [
      { path: '/studio/tools/:id', element: <ToolEditorPage /> },
      { path: '/studio/tools', element: <div>Tools list</div> },
    ],
    { initialEntries: [path] },
  )
  return render(<RouterProvider router={router} />)
}

beforeEach(() => {
  vi.mocked(api.get).mockReset()
  vi.mocked(api.post).mockReset()
  vi.mocked(api.patch).mockReset()
})

describe('ToolEditorPage', () => {
  it('asks which kind of tool to create before showing a form', async () => {
    const user = userEvent.setup()
    renderEditor('/studio/tools/new')

    expect(screen.getByRole('heading', { name: 'What kind of tool?' })).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /knowledge base/i }))

    expect(await screen.findByRole('heading', { name: 'New knowledge tool' })).toBeInTheDocument()
  })

  it('creates an agent tool that calls a chosen agent', async () => {
    vi.mocked(api.get).mockResolvedValue({
      agents: [{ id: 'agent-9', name: 'Researcher' }],
      nextCursor: null,
    })
    vi.mocked(api.post).mockResolvedValue({ tool: { ...TOOL, id: 'tool-2', kind: 'agent' } })
    const user = userEvent.setup()
    renderEditor('/studio/tools/new?kind=agent')

    await user.type(screen.getByLabelText('Name'), 'ask_researcher')
    await user.type(screen.getByLabelText('Description'), 'Ask the researcher.')
    await user.selectOptions(await screen.findByLabelText('Agent to call'), 'agent-9')
    await user.click(screen.getByRole('button', { name: /save/i }))

    await waitFor(() =>
      expect(api.post).toHaveBeenCalledWith('/tools', {
        name: 'ask_researcher',
        description: 'Ask the researcher.',
        agentId: 'agent-9',
        kind: 'agent',
      }),
    )
  })

  const SERVERS = {
    connections: [
      {
        id: 'conn-1',
        kind: 'mcp',
        name: 'GitHub',
        url: 'https://mcp.example.com/mcp',
      },
    ],
    nextCursor: null,
  }

  it('creates an MCP tool that uses a saved connection', async () => {
    vi.mocked(api.get).mockResolvedValue(SERVERS)
    vi.mocked(api.post).mockResolvedValue({ tool: { ...TOOL, id: 'tool-3', kind: 'mcp' } })
    const user = userEvent.setup()
    renderEditor('/studio/tools/new?kind=mcp')

    await user.type(screen.getByLabelText('Name'), 'github')
    await user.type(screen.getByLabelText('Description'), 'GitHub tools.')
    await screen.findByRole('option', { name: /GitHub/ })
    await user.selectOptions(screen.getByLabelText('Connection'), 'conn-1')
    await user.click(screen.getByRole('button', { name: /save/i }))

    await waitFor(() =>
      expect(api.post).toHaveBeenCalledWith('/tools', {
        name: 'github',
        description: 'GitHub tools.',
        connectionId: 'conn-1',
        kind: 'mcp',
      }),
    )
  })

  it('tests the chosen connection and lists the server tools', async () => {
    const saved: CustomTool = { ...TOOL, kind: 'mcp', connectionId: 'conn-1' }
    vi.mocked(api.get).mockImplementation((path: string) => {
      if (path === '/connections/conn-1/tools') {
        return Promise.resolve({ tools: [{ name: 'search_issues', description: 'Search.' }] })
      }
      return Promise.resolve(path.startsWith('/connections') ? SERVERS : { tool: saved })
    })
    const user = userEvent.setup()
    renderEditor('/studio/tools/tool-1')

    await user.click(await screen.findByRole('button', { name: 'Test connection' }))

    expect(await screen.findByText('search_issues')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /save/i })).toBeDisabled()
  })

  it('shows server field errors when a new tool is rejected', async () => {
    vi.mocked(api.post).mockRejectedValue(
      new FieldError('VALIDATION_ERROR', 'Check the highlighted fields.', {
        url_template: 'The URL must start with https://.',
      }),
    )
    const user = userEvent.setup()
    renderEditor('/studio/tools/new?kind=http')

    await user.type(screen.getByLabelText('Name'), 'order_status')
    await user.click(screen.getByRole('button', { name: /save/i }))

    expect(await screen.findByText('The URL must start with https://.')).toBeInTheDocument()
    expect(api.post).toHaveBeenCalledWith(
      '/tools',
      expect.objectContaining({ name: 'order_status', urlTemplate: 'https://' }),
    )
  })

  it('loads a saved tool and saves edits against its version', async () => {
    vi.mocked(api.get).mockResolvedValue({ tool: TOOL })
    vi.mocked(api.patch).mockResolvedValue({ tool: { ...TOOL, version: 4 } })
    const user = userEvent.setup()
    renderEditor('/studio/tools/tool-1')

    const description = await screen.findByLabelText('Description')
    expect(screen.getByLabelText('Name')).toHaveValue('order_status')
    expect(screen.getByLabelText('Input 1 name')).toHaveValue('order_id')

    await user.type(description, ' More detail.')
    await user.click(screen.getByRole('button', { name: /save/i }))

    await waitFor(() =>
      expect(api.patch).toHaveBeenCalledWith(
        '/tools/tool-1',
        expect.objectContaining({ version: 3, description: 'Look up an order. More detail.' }),
      ),
    )
  })

  it('adds an input row and marks it required', async () => {
    vi.mocked(api.get).mockResolvedValue({ tool: { ...TOOL, parameters: [] } })
    const user = userEvent.setup()
    renderEditor('/studio/tools/tool-1')

    await user.click(await screen.findByRole('button', { name: /add input/i }))
    await user.type(screen.getByLabelText('Input 1 name'), 'expand')
    await user.click(screen.getByRole('checkbox', { name: /required/i }))

    expect(screen.getByLabelText('Input 1 name')).toHaveValue('expand')
    expect(screen.getByRole('checkbox', { name: /required/i })).toBeChecked()
  })

  it('saves the method, headers and JSON body', async () => {
    vi.mocked(api.get).mockResolvedValue({ tool: TOOL })
    vi.mocked(api.patch).mockResolvedValue({ tool: { ...TOOL, version: 4, method: 'POST' } })
    const user = userEvent.setup()
    renderEditor('/studio/tools/tool-1')

    await screen.findByLabelText('Description')
    await user.selectOptions(screen.getByLabelText('Method'), 'POST')
    await user.type(screen.getByLabelText('Headers'), 'X-Api-Key: key-123')
    // user-event reads `{` as the start of a key, so a literal brace is typed as `{{`.
    await user.type(screen.getByLabelText('Body (JSON)'), '{{"order_id":"{{order_id}"}')
    await user.click(screen.getByRole('button', { name: /save/i }))

    await waitFor(() =>
      expect(api.patch).toHaveBeenCalledWith(
        '/tools/tool-1',
        expect.objectContaining({
          version: 3,
          method: 'POST',
          headers: { 'X-Api-Key': 'key-123' },
          body: { order_id: '{order_id}' },
        }),
      ),
    )
  })

  it('does not save an invalid JSON body', async () => {
    vi.mocked(api.get).mockResolvedValue({ tool: TOOL })
    const user = userEvent.setup()
    renderEditor('/studio/tools/tool-1')

    await screen.findByLabelText('Description')
    await user.type(screen.getByLabelText('Body (JSON)'), '{{oops')
    await user.click(screen.getByRole('button', { name: /save/i }))

    expect(await screen.findByText('The body is not valid JSON.')).toBeInTheDocument()
    expect(api.patch).not.toHaveBeenCalled()
  })
})
