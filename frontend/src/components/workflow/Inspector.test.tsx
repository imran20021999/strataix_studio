import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { Agent, Connection } from '../../api/types'
import type { WorkflowNode } from '../../workflow/types'
import type { WorkspaceData } from '../../workflow/useWorkspace'

vi.mock('../../api/client', () => ({
  api: { get: vi.fn() },
  apiErrorMessage: (error: unknown) =>
    error instanceof Error ? error.message : 'Something went wrong.',
}))

import { api } from '../../api/client'
import { Inspector } from './Inspector'

const connection = (patch: Partial<Connection>): Connection => ({
  id: 'c1',
  kind: 'llm',
  name: 'Key',
  provider: 'anthropic',
  url: '',
  secretHint: '',
  headerNames: [],
  createdAt: '',
  updatedAt: '',
  ...patch,
})

const workspace: WorkspaceData = {
  agents: [{ id: 'a1', name: 'Triage' } as Agent],
  connections: [
    connection({ id: 'llm1', name: 'Anthropic key' }),
    connection({
      id: 'mcp1',
      kind: 'mcp',
      name: 'Calc',
      provider: null,
      url: 'https://x.test/mcp',
    }),
  ],
  providers: [
    {
      id: 'anthropic',
      label: 'Anthropic',
      configured: true,
      defaultModel: 'claude-sonnet-5-5',
      models: [{ id: 'claude-sonnet-5-5', label: 'Claude Sonnet 5.5' }],
      hostedTools: [],
    },
  ],
  ready: true,
}

const node = (type: WorkflowNode['type'], data: WorkflowNode['data'] = {}): WorkflowNode => ({
  id: type === 'mcp_tool' ? 'tool1' : `${type}1`,
  type,
  position: { x: 0, y: 0 },
  data,
})

function setup(selected: WorkflowNode | undefined, steps: string[] = []) {
  const onChange = vi.fn()
  render(
    <Inspector
      node={selected}
      steps={steps}
      workspace={workspace}
      onChange={onChange}
      onDelete={vi.fn()}
    />,
  )
  return onChange
}

beforeEach(() => vi.resetAllMocks())

describe('Inspector', () => {
  it('explains how to start when nothing is selected', () => {
    setup(undefined)

    expect(screen.getByText(/Select a step to edit it/)).toBeInTheDocument()
  })

  it('picks a saved agent and keeps its name for the card', async () => {
    const user = userEvent.setup()
    const onChange = setup(node('agent', { agentSource: 'saved', prompt: '{{input}}' }))

    await user.selectOptions(screen.getByLabelText('Agent', { selector: 'select' }), 'a1')

    expect(onChange).toHaveBeenCalledWith({ agentId: 'a1', agentName: 'Triage' })
  })

  it('switches to a model set up on the step and starts from the key’s default model', async () => {
    const user = userEvent.setup()
    const onChange = setup(node('agent', { agentSource: 'inline' }))

    expect(screen.getByLabelText('System prompt')).toBeInTheDocument()
    await user.selectOptions(screen.getByLabelText('Model key'), 'llm1')

    expect(onChange).toHaveBeenCalledWith({
      connectionId: 'llm1',
      model: 'claude-sonnet-5-5',
    })
  })

  it('inserts a placeholder for an earlier step into the prompt', async () => {
    const user = userEvent.setup()
    const onChange = setup(node('agent', { agentSource: 'saved', prompt: 'Summarise: ' }), [
      'tool1',
    ])

    await user.click(screen.getByRole('button', { name: 'tool1' }))

    expect(onChange).toHaveBeenLastCalledWith({ prompt: 'Summarise: {{nodes.tool1}}' })
  })

  it('lists a server’s tools and shows one box per argument', async () => {
    vi.mocked(api.get).mockResolvedValue({
      tools: [
        {
          name: 'add',
          description: 'Add two numbers.',
          arguments: [
            { name: 'a', type: 'integer', required: true, description: '' },
            { name: 'b', type: 'integer', required: false, description: 'The other one' },
          ],
        },
      ],
    })
    const user = userEvent.setup()
    const onChange = setup(
      node('mcp_tool', { connectionId: 'mcp1', toolName: 'add', arguments: { a: 2 } }),
    )

    expect(await screen.findByLabelText('a *')).toHaveValue('2')
    await user.type(screen.getByLabelText('b'), '5')

    expect(screen.getByText('The other one')).toBeInTheDocument()
    expect(onChange).toHaveBeenLastCalledWith({ arguments: { a: 2, b: 5 } })
  })

  it('falls back to JSON arguments when the server cannot be reached', async () => {
    vi.mocked(api.get).mockRejectedValue(new Error('Could not connect to the MCP server.'))
    const user = userEvent.setup()
    const onChange = setup(node('mcp_tool', { connectionId: 'mcp1', arguments: {} }))

    expect(await screen.findByRole('alert')).toHaveTextContent('Could not connect')
    await user.type(screen.getByLabelText('Arguments (JSON)'), '{{"a":1}')

    await waitFor(() => expect(onChange).toHaveBeenLastCalledWith({ arguments: { a: 1 } }))
  })

  it('edits what an output returns', async () => {
    const user = userEvent.setup()
    const onChange = setup(node('output', { value: '' }), ['agent1'])

    await user.click(screen.getByRole('button', { name: 'agent1' }))

    expect(onChange).toHaveBeenCalledWith({ value: '{{nodes.agent1}}' })
  })
})
