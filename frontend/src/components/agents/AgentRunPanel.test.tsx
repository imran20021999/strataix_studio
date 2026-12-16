import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { Agent } from '../../api/types'
import { AgentRunPanel } from './AgentRunPanel'

vi.mock('../../api/client', () => ({
  api: { stream: vi.fn() },
  apiErrorMessage: (error: unknown) =>
    error instanceof Error ? error.message : 'Something went wrong.',
}))

import { api } from '../../api/client'

const AGENT: Agent = {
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
}

function scriptStream(
  frames: Array<[string, unknown]>,
  { waitForAbort = false }: { waitForAbort?: boolean } = {},
) {
  vi.mocked(api.stream).mockImplementation(async (_path, _body, handlers) => {
    for (const [event, data] of frames) {
      handlers.onEvent({ event, data: JSON.stringify(data) })
    }
    if (waitForAbort) {
      await new Promise<void>((_resolve, reject) => {
        handlers.signal?.addEventListener('abort', () => {
          reject(new DOMException('The operation was aborted.', 'AbortError'))
        })
      })
    }
  })
}

beforeEach(() => {
  vi.mocked(api.stream).mockReset()
})

afterEach(() => {
  vi.clearAllMocks()
})

describe('AgentRunPanel', () => {
  it('streams text, usage and completion', async () => {
    scriptStream([
      [
        'start',
        {
          runId: 'r1',
          agentId: 'agent-1',
          provider: 'anthropic',
          model: 'claude-sonnet-5-5',
          startedAt: '',
        },
      ],
      ['delta', { text: 'Hel' }],
      ['delta', { text: 'lo' }],
      ['usage', { inputTokens: 7, outputTokens: 2 }],
      ['done', { status: 'completed', stopReason: 'end_turn', finishedAt: '' }],
    ])
    const user = userEvent.setup()
    render(<AgentRunPanel agent={AGENT} dirty={false} providerConfigured />)

    await user.type(screen.getByLabelText('Prompt'), 'Say hello')
    await user.click(screen.getByRole('button', { name: /run/i }))

    expect(await screen.findByText('Hello')).toBeInTheDocument()
    expect(screen.getByText(/7 in · 2 out/)).toBeInTheDocument()
    expect(screen.getByText('Completed')).toBeInTheDocument()
    expect(api.stream).toHaveBeenCalledWith(
      '/agents/agent-1/run',
      { prompt: 'Say hello' },
      expect.objectContaining({ onEvent: expect.any(Function) }),
    )
  })

  it('disables runs when the agent provider has no server key', () => {
    render(
      <AgentRunPanel
        agent={{ ...AGENT, provider: 'deepseek', model: 'deepseek-flash' }}
        dirty={false}
        providerConfigured={false}
      />,
    )

    expect(screen.getByRole('button', { name: /run/i })).toBeDisabled()
    expect(
      screen.getByText('No DeepSeek key yet. Add one on the Connections page.'),
    ).toBeInTheDocument()
  })

  it('waits for unsaved edits before running', () => {
    render(<AgentRunPanel agent={AGENT} dirty providerConfigured />)

    expect(screen.getByRole('button', { name: /run/i })).toBeDisabled()
    expect(screen.getByText(/save your changes/i)).toBeInTheDocument()
  })

  it('surfaces a failed run from the terminal frame', async () => {
    scriptStream([
      ['delta', { text: 'Partial' }],
      [
        'done',
        {
          status: 'failed',
          stopReason: null,
          finishedAt: '',
          error: { code: 'MODEL_RATE_LIMITED', message: 'The model is busy right now.' },
        },
      ],
    ])
    const user = userEvent.setup()
    render(<AgentRunPanel agent={AGENT} dirty={false} providerConfigured />)

    await user.type(screen.getByLabelText('Prompt'), 'Hi')
    await user.click(screen.getByRole('button', { name: /run/i }))

    expect(await screen.findByRole('alert')).toHaveTextContent('The model is busy right now.')
    expect(screen.getByText('Failed')).toBeInTheDocument()
    expect(screen.getByText('Partial')).toBeInTheDocument()
  })

  it('shows tool calls and their results during a run', async () => {
    scriptStream([
      [
        'tool:start',
        { id: 'call_1', name: 'http_request', input: { url: 'https://api.example.com/x' } },
      ],
      ['tool:end', { id: 'call_1', name: 'http_request', ok: true, summary: 'HTTP 200' }],
      ['delta', { text: 'Shipped.' }],
      ['done', { status: 'completed', stopReason: 'end_turn', finishedAt: '' }],
    ])
    const user = userEvent.setup()
    render(
      <AgentRunPanel
        agent={{ ...AGENT, tools: ['http_request'] }}
        dirty={false}
        providerConfigured
      />,
    )

    await user.type(screen.getByLabelText('Prompt'), 'Check order 1')
    await user.click(screen.getByRole('button', { name: /run/i }))

    expect(await screen.findByText('Shipped.')).toBeInTheDocument()
    const tools = screen.getByRole('list', { name: 'Tool calls' })
    expect(within(tools).getByText('http_request')).toBeInTheDocument()
    expect(within(tools).getByText('HTTP 200')).toBeInTheDocument()
  })

  it('stops a stream and keeps the partial reply', async () => {
    scriptStream([['delta', { text: 'One two' }]], { waitForAbort: true })
    const user = userEvent.setup()
    render(<AgentRunPanel agent={AGENT} dirty={false} providerConfigured />)

    await user.type(screen.getByLabelText('Prompt'), 'Count')
    await user.click(screen.getByRole('button', { name: /run/i }))
    expect(await screen.findByText('One two')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: /stop/i }))

    expect(await screen.findByText(/partial response kept/i)).toBeInTheDocument()
    expect(screen.getByText('One two')).toBeInTheDocument()
  })
})
