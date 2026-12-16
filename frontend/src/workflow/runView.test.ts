import { describe, expect, it } from 'vitest'
import type { FlowRun } from '../api/types'
import {
  applyEvent,
  EMPTY_VIEW,
  nodeStates,
  type RunView,
  type StoredRunEvent,
  settle,
} from './runView'

function replay(events: [string, unknown][], from: RunView = EMPTY_VIEW): RunView {
  return events.reduce(
    (view, [type, data], index) =>
      applyEvent(view, { id: from.lastSeq + index + 1, type, data } satisfies StoredRunEvent),
    from,
  )
}

const SUCCESS: [string, unknown][] = [
  ['start', { attempt: 1 }],
  ['node:start', { nodeId: 'ask' }],
  ['message', { nodeId: 'ask', text: 'Seven.' }],
  ['tool:start', { id: 'ask:c1', nodeId: 'ask', name: 'add', input: { a: 2 } }],
  ['tool:end', { id: 'ask:c1', nodeId: 'ask', name: 'add', ok: true, summary: '7' }],
  ['usage', { inputTokens: 10, outputTokens: 3 }],
  ['node:end', { nodeId: 'ask', output: 'Seven.' }],
  ['done', { status: 'succeeded', output: 'Total 7', error: null }],
]

describe('applyEvent', () => {
  it('builds the steps, tools, tokens and result of a run', () => {
    const view = replay(SUCCESS)

    expect(view.status).toBe('succeeded')
    expect(view.output).toBe('Total 7')
    expect([view.tokensIn, view.tokensOut]).toEqual([10, 3])
    expect(view.steps).toEqual([
      {
        nodeId: 'ask',
        state: 'done',
        texts: ['Seven.'],
        tools: [{ id: 'ask:c1', name: 'add', input: { a: 2 }, ok: true, summary: '7' }],
        output: 'Seven.',
      },
    ])
    expect(nodeStates(view)).toEqual({ ask: 'done' })
  })

  it('shows a running step until it ends', () => {
    const view = replay(SUCCESS.slice(0, 3))

    expect(view.status).toBe('running')
    expect(view.steps[0].state).toBe('running')
  })

  it('marks the step that was running as failed when the run fails', () => {
    const view = replay([
      ['start', { attempt: 1 }],
      ['node:start', { nodeId: 'ask' }],
      ['done', { status: 'failed', output: null, error: "The server's model key was rejected." }],
    ])

    expect(view.status).toBe('failed')
    expect(view.error).toBe("The server's model key was rejected.")
    expect(view.steps[0].state).toBe('failed')
  })

  it('marks a running step as cancelled when the run is cancelled', () => {
    const view = replay([
      ['node:start', { nodeId: 'ask' }],
      ['done', { status: 'cancelled', output: null, error: null }],
    ])

    expect(view.steps[0].state).toBe('cancelled')
  })

  it('ignores an event it has already seen', () => {
    const view = replay(SUCCESS)

    expect(
      applyEvent(view, { id: 3, type: 'message', data: { nodeId: 'ask', text: 'Again' } }),
    ).toBe(view)
  })

  it('starts a step over after a crash instead of adding to it', () => {
    const view = replay([
      ['start', { attempt: 1 }],
      ['node:start', { nodeId: 'ask' }],
      ['message', { nodeId: 'ask', text: 'First try' }],
      ['start', { attempt: 2 }],
      ['node:start', { nodeId: 'ask' }],
      ['message', { nodeId: 'ask', text: 'Second try' }],
    ])

    expect(view.attempts).toBe(2)
    expect(view.steps).toHaveLength(1)
    expect(view.steps[0].texts).toEqual(['Second try'])
  })

  it('keeps unknown events and malformed data from breaking the view', () => {
    const view = replay([
      ['mystery', { nodeId: 'x' }],
      ['message', null],
    ])

    expect(view.steps.map((step) => step.nodeId)).toEqual([''])
  })
})

describe('settle', () => {
  const run = (patch: Partial<FlowRun>): FlowRun => ({
    id: 'r',
    flowVersionId: 'v',
    status: 'succeeded',
    input: 'i',
    output: 'done!',
    error: null,
    tokensIn: 4,
    tokensOut: 2,
    cancelRequested: false,
    createdAt: '',
    updatedAt: '',
    ...patch,
  })

  it('shows a finished run from its stored record', () => {
    const view = settle(EMPTY_VIEW, run({}))

    expect([view.status, view.output, view.tokensIn, view.tokensOut]).toEqual([
      'succeeded',
      'done!',
      4,
      2,
    ])
  })

  it('only updates the status of a run that has not finished', () => {
    const view = settle(EMPTY_VIEW, run({ status: 'running', output: null }))

    expect(view.status).toBe('running')
    expect(view.output).toBeNull()
  })
})
