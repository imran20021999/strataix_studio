import { act, renderHook, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { Agent, Connection } from '../api/types'

vi.mock('../api/client', () => ({
  api: { get: vi.fn(), post: vi.fn() },
  apiErrorMessage: (error: unknown) =>
    error instanceof Error ? error.message : 'Something went wrong.',
}))

import { api } from '../api/client'
import { toFlowDocument } from './flowDocument'
import { AGENT_ID, savedAgentLine } from './testGraphs'
import { useFlowPublish } from './useFlowPublish'

const workspace = {
  agents: [{ id: AGENT_ID, name: 'Triage' } as Agent],
  connections: [] as Connection[],
}

const VERSION = { id: 'v1', version: 1, createdAt: '2026-12-15T00:00:00Z' }

function setup(
  published: unknown,
  overrides: { dirty?: boolean; save?: () => Promise<boolean> } = {},
) {
  vi.mocked(api.get).mockResolvedValue(published)
  const save = overrides.save ?? vi.fn().mockResolvedValue(true)
  const graph = savedAgentLine()
  const hook = renderHook(() =>
    useFlowPublish({ id: 'f1', graph, workspace, dirty: overrides.dirty ?? false, save }),
  )
  return { ...hook, save, graph }
}

beforeEach(() => vi.resetAllMocks())

describe('useFlowPublish', () => {
  it('knows when nothing has been published', async () => {
    const { result } = setup({ version: null, flow: null })

    expect(result.current.state).toBe('loading')
    await waitFor(() => expect(result.current.state).toBe('none'))
  })

  it('says current when the canvas matches the published flow, changed when it does not', async () => {
    const flow = toFlowDocument(savedAgentLine())
    const { result } = setup({ version: VERSION, flow })
    await waitFor(() => expect(result.current.state).toBe('current'))

    const changed = setup({
      version: VERSION,
      flow: { ...flow, nodes: flow.nodes.map((node) => ({ ...node, config: { value: 'other' } })) },
    })
    await waitFor(() => expect(changed.result.current.state).toBe('changed'))
  })

  it('lists the problems and publishes nothing when the flow is not finished', async () => {
    vi.mocked(api.get).mockResolvedValue({ version: null, flow: null })
    const graph = savedAgentLine()
    graph.nodes[1].data.agentId = undefined
    const { result } = renderHook(() =>
      useFlowPublish({ id: 'f1', graph, workspace, dirty: false, save: vi.fn() }),
    )
    await waitFor(() => expect(result.current.state).toBe('none'))

    await act(() => result.current.publish())

    expect(result.current.issues.map((issue) => issue.message)).toEqual(['"Agent" needs an agent.'])
    expect(api.post).not.toHaveBeenCalled()
  })

  it('saves unsaved changes first, then publishes the flow document', async () => {
    vi.mocked(api.post).mockResolvedValue({ version: VERSION })
    const { result, save } = setup({ version: null, flow: null }, { dirty: true })
    await waitFor(() => expect(result.current.state).toBe('none'))

    await act(() => result.current.publish())

    expect(save).toHaveBeenCalled()
    expect(api.post).toHaveBeenCalledWith('/flows/f1/publish', {
      flow: toFlowDocument(savedAgentLine()),
    })
    expect(result.current.state).toBe('current')
    expect(result.current.version).toEqual(VERSION)
  })

  it('does not publish when the save fails', async () => {
    const { result } = setup(
      { version: null, flow: null },
      { dirty: true, save: vi.fn().mockResolvedValue(false) },
    )
    await waitFor(() => expect(result.current.state).toBe('none'))

    await act(() => result.current.publish())

    expect(api.post).not.toHaveBeenCalled()
  })

  it('shows the server’s reason when publishing is refused', async () => {
    vi.mocked(api.post).mockRejectedValue(new Error('agent: not found'))
    const { result } = setup({ version: null, flow: null })
    await waitFor(() => expect(result.current.state).toBe('none'))

    await act(() => result.current.publish())

    expect(result.current.error).toBe('agent: not found')
    expect(result.current.state).toBe('none')
  })
})
