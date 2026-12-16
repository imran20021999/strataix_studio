import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, RouterProvider } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { Agent, ProviderInfo } from '../../api/types'

vi.mock('../../lib/usePermission', () => ({ usePermission: () => true }))

vi.mock('../../api/client', () => {
  class ApiError extends Error {
    code: string
    fields?: Record<string, string>
    constructor(code: string, message: string) {
      super(message)
      this.code = code
    }
  }
  return {
    ApiError,
    api: { get: vi.fn(), post: vi.fn(), patch: vi.fn(), delete: vi.fn(), stream: vi.fn() },
    apiErrorMessage: (error: unknown) =>
      error instanceof Error ? error.message : 'Something went wrong.',
  }
})

import { api } from '../../api/client'
import AgentEditorPage from './AgentEditorPage'

const PROVIDERS: ProviderInfo[] = [
  {
    id: 'anthropic',
    label: 'Anthropic',
    configured: true,
    models: [{ id: 'claude-sonnet-5-5', label: 'Claude Sonnet 5.5' }],
    defaultModel: 'claude-sonnet-5-5',
  },
  {
    id: 'deepseek',
    label: 'DeepSeek',
    configured: false,
    models: [
      { id: 'deepseek-flash', label: 'deepseek-flash' },
      { id: 'deepseek-v4-pro', label: 'deepseek-v4-pro' },
    ],
    defaultModel: 'deepseek-flash',
  },
  {
    id: 'openai',
    label: 'OpenAI',
    configured: true,
    models: [{ id: 'gpt-5.4', label: 'gpt-5.4' }],
    defaultModel: 'gpt-5.4',
  },
]

function agent(overrides: Partial<Agent> = {}): Agent {
  return {
    id: 'agent-1',
    name: 'Triage',
    description: '',
    provider: 'anthropic',
    model: 'claude-sonnet-5-5',
    systemPrompt: 'Sort requests.',
    temperature: 0.7,
    maxTokens: 1024,
    tools: [],
    version: 1,
    createdAt: '2026-12-01T10:00:00Z',
    updatedAt: '2026-12-01T10:00:00Z',
    ...overrides,
  }
}

function mockRoutes(routes: Record<string, unknown>) {
  vi.mocked(api.get).mockImplementation(async (path: string) => {
    const value = routes[path]
    if (value instanceof Error) throw value
    return value
  })
}

function renderEditor() {
  const router = createMemoryRouter(
    [
      { path: '/studio/agents/:id', element: <AgentEditorPage /> },
      { path: '/studio/agents', element: <div>Agents list</div> },
    ],
    { initialEntries: ['/studio/agents/agent-1'] },
  )
  return render(<RouterProvider router={router} />)
}

beforeEach(() => {
  vi.mocked(api.get).mockReset()
})

describe('AgentEditorPage providers', () => {
  it('lists providers and the saved provider models', async () => {
    mockRoutes({
      '/providers': { providers: PROVIDERS },
      '/agents/agent-1': { agent: agent({ provider: 'openai', model: 'gpt-5.4' }) },
    })
    renderEditor()

    const provider = await screen.findByLabelText('Provider')
    expect(provider).toHaveValue('openai')
    expect(within(provider).getByRole('option', { name: 'DeepSeek (no key)' })).toBeInTheDocument()

    const model = screen.getByLabelText('Model')
    expect(model).toHaveValue('gpt-5.4')
  })

  it('switching provider selects that provider default model', async () => {
    mockRoutes({
      '/providers': { providers: PROVIDERS },
      '/agents/agent-1': { agent: agent() },
    })
    const user = userEvent.setup()
    renderEditor()

    await user.selectOptions(await screen.findByLabelText('Provider'), 'deepseek')

    expect(screen.getByLabelText('Model')).toHaveValue('deepseek-flash')
    expect(
      within(screen.getByLabelText('Model')).getByRole('option', { name: 'deepseek-v4-pro' }),
    ).toBeInTheDocument()
  })

  it('keeps a saved model that is missing from the catalog selectable', async () => {
    mockRoutes({
      '/providers': { providers: PROVIDERS },
      '/agents/agent-1': { agent: agent({ provider: 'openai', model: 'gpt-retired-x' }) },
    })
    renderEditor()

    const model = await screen.findByLabelText('Model')
    expect(model).toHaveValue('gpt-retired-x')
    expect(within(model).getByRole('option', { name: 'gpt-retired-x' })).toBeInTheDocument()
  })

  it('disables the run panel when the agent provider has no server key', async () => {
    mockRoutes({
      '/providers': { providers: PROVIDERS },
      '/agents/agent-1': { agent: agent({ provider: 'deepseek', model: 'deepseek-flash' }) },
    })
    renderEditor()

    expect(
      await screen.findByText('No DeepSeek key yet. Add one on the Connections page.'),
    ).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /run/i })).toBeDisabled()
  })

  it('still loads the agent with built-in providers when discovery fails', async () => {
    mockRoutes({
      '/providers': new Error('providers unavailable'),
      '/agents/agent-1': { agent: agent() },
    })
    renderEditor()

    expect(await screen.findByLabelText('Provider')).toHaveValue('anthropic')
    const options = within(screen.getByLabelText('Provider')).getAllByRole('option')
    expect(options.map((option) => option.textContent)).toEqual([
      'Anthropic',
      'DeepSeek',
      'OpenAI',
      'Google Gemini',
      'Mistral',
    ])
  })
})
