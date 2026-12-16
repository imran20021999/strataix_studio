import { act, renderHook, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { WatchHandlers } from '../api/client'

vi.mock('../api/client', () => ({
  api: { get: vi.fn(), post: vi.fn(), watch: vi.fn() },
  apiErrorMessage: (error: unknown) =>
    error instanceof Error ? error.message : 'Something went wrong.',
}))

import { api } from '../api/client'
import { useFlowRun } from './useFlowRun'

const RUN = {
  id: 'r1',
  flowVersionId: 'v1',
  status: 'queued',
  input: 'hello',
  output: null,
  error: null,
  tokensIn: 0,
  tokensOut: 0,
  cancelRequested: false,
  createdAt: '2026-12-15T00:00:00Z',
  updatedAt: '2026-12-15T00:00:00Z',
}

let handlers: WatchHandlers
const stop = vi.fn()

beforeEach(() => {
  vi.resetAllMocks()
  vi.mocked(api.get).mockImplementation(async (path: string) =>
    path.startsWith('/flows/')
      ? { runs: [], nextCursor: null }
      : { run: { ...RUN, status: 'succeeded', output: 'ok', tokensIn: 5 } },
  )
  vi.mocked(api.post).mockResolvedValue({ run: RUN })
  vi.mocked(api.watch).mockImplementation((_path, _types, given) => {
    handlers = given
    return stop
  })
})

describe('useFlowRun', () => {
  it('starts a run and follows its events as they arrive', async () => {
    const { result } = renderHook(() => useFlowRun('f1'))

    await act(() => result.current.start('hello', 2))

    expect(api.post).toHaveBeenCalledWith('/flows/f1/runs', { input: 'hello' })
    expect(api.watch).toHaveBeenCalledWith(
      '/runs/r1/events',
      expect.arrayContaining(['done']),
      expect.anything(),
    )
    expect(result.current.watched).toEqual({ id: 'r1', input: 'hello', version: 2 })

    act(() => handlers.onEvent({ id: 1, type: 'start', data: { attempt: 1 } }))
    act(() => handlers.onEvent({ id: 2, type: 'node:start', data: { nodeId: 'ask' } }))

    expect(result.current.running).toBe(true)
    expect(result.current.states).toEqual({ ask: 'running' })
  })

  it('finishes from the stored record when the stream ends', async () => {
    const { result } = renderHook(() => useFlowRun('f1'))
    await act(() => result.current.start('hello', 1))

    act(() =>
      handlers.onEvent({
        id: 1,
        type: 'done',
        data: { status: 'succeeded', output: 'ok', error: null },
      }),
    )
    act(() => handlers.onEnd('done'))

    await waitFor(() => expect(result.current.view.tokensIn).toBe(5))
    expect(result.current.running).toBe(false)
    expect(result.current.view.output).toBe('ok')
  })

  it('reads the run when the stream has nothing newer to send', async () => {
    const { result } = renderHook(() => useFlowRun('f1'))
    await act(() => result.current.open({ ...RUN, version: 3, status: 'succeeded' } as never))

    act(() => handlers.onEnd('closed'))

    await waitFor(() => expect(result.current.view.status).toBe('succeeded'))
    expect(result.current.view.output).toBe('ok')
  })

  it('stops following when the run is cleared', async () => {
    const { result } = renderHook(() => useFlowRun('f1'))
    await act(() => result.current.start('hello', 1))

    act(() => result.current.clear())

    expect(stop).toHaveBeenCalled()
    expect(result.current.watched).toBeNull()
  })

  it('cancels the watched run', async () => {
    const { result } = renderHook(() => useFlowRun('f1'))
    await act(() => result.current.start('hello', 1))

    await act(() => result.current.cancel())

    expect(api.post).toHaveBeenLastCalledWith('/runs/r1/cancel')
  })

  it('shows why a run could not start', async () => {
    vi.mocked(api.post).mockRejectedValue(new Error('Publish this flow version before running it.'))
    const { result } = renderHook(() => useFlowRun('f1'))

    await act(() => result.current.start('hello', null))

    expect(result.current.error).toBe('Publish this flow version before running it.')
    expect(result.current.watched).toBeNull()
  })
})
