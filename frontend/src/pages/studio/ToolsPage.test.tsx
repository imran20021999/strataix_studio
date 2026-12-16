import { render, screen, within } from '@testing-library/react'
import { createMemoryRouter, RouterProvider } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { CustomTool } from '../../api/types'

vi.mock('../../lib/usePermission', () => ({ usePermission: () => true }))

vi.mock('../../api/client', () => ({
  api: { get: vi.fn(), post: vi.fn(), patch: vi.fn(), delete: vi.fn(), stream: vi.fn() },
  apiErrorMessage: (error: unknown) =>
    error instanceof Error ? error.message : 'Something went wrong.',
}))

import { api } from '../../api/client'
import ToolsPage from './ToolsPage'

const TOOL: CustomTool = {
  id: 'tool-1',
  kind: 'http',
  name: 'order_status',
  description: 'Look up an order.',
  urlTemplate: 'https://api.example.com/orders/{order_id}',
  parameters: [{ name: 'order_id', type: 'string', description: '', required: true }],
  method: 'GET',
  headers: {},
  body: {},
  version: 1,
  createdAt: '2026-12-01T10:00:00Z',
  updatedAt: '2026-12-01T10:00:00Z',
}

function renderPage() {
  const router = createMemoryRouter(
    [
      { path: '/studio/tools', element: <ToolsPage /> },
      { path: '/studio/tools/new', element: <div>New tool form</div> },
      { path: '/studio/tools/:id', element: <div>Tool editor</div> },
    ],
    { initialEntries: ['/studio/tools'] },
  )
  return render(<RouterProvider router={router} />)
}

beforeEach(() => {
  vi.mocked(api.get).mockReset()
})

describe('ToolsPage', () => {
  it('lists your tools and the read-only built-in tools', async () => {
    vi.mocked(api.get).mockResolvedValue({ tools: [TOOL], nextCursor: null })
    renderPage()

    expect(await screen.findByRole('link', { name: /order_status/ })).toHaveAttribute(
      'href',
      '/studio/tools/tool-1',
    )
    const builtIn = screen.getByRole('heading', { name: 'Built in' }).parentElement
    expect(builtIn).not.toBeNull()
    expect(within(builtIn as HTMLElement).getByText('HTTP request')).toBeInTheDocument()
    expect(within(builtIn as HTMLElement).queryByRole('link')).toBeNull()
  })

  it('shows an empty state with a way to create a tool', async () => {
    vi.mocked(api.get).mockResolvedValue({ tools: [], nextCursor: null })
    renderPage()

    expect(await screen.findByText('No tools yet')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /create your first tool/i })).toBeInTheDocument()
  })
})
