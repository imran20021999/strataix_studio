import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import type { FlowRunItem } from '../../api/types'
import { applyEvent, EMPTY_VIEW, type RunView } from '../../workflow/runView'
import { RunPanel } from './RunPanel'

type Props = Parameters<typeof RunPanel>[0]

function props(overrides: Partial<Props> = {}): Props {
  return {
    publishState: 'current',
    publishedVersion: 2,
    watched: null,
    view: EMPTY_VIEW,
    running: false,
    starting: false,
    error: null,
    issues: [],
    history: [],
    hasMore: false,
    labels: { ask: 'Ask the model' },
    onRun: vi.fn(),
    onPublish: vi.fn(),
    onCancel: vi.fn(),
    onClear: vi.fn(),
    onOpen: vi.fn(),
    onLoadMore: vi.fn(),
    onSelectIssue: vi.fn(),
    ...overrides,
  }
}

function viewOf(events: [string, unknown][]): RunView {
  return events.reduce(
    (view, [type, data], index) => applyEvent(view, { id: index + 1, type, data }),
    EMPTY_VIEW,
  )
}

describe('RunPanel', () => {
  it('runs the typed input once the flow is published', async () => {
    const onRun = vi.fn()
    const user = userEvent.setup()
    render(<RunPanel {...props({ onRun })} />)
    const run = screen.getByRole('button', { name: 'Run' })
    expect(run).toBeDisabled()

    await user.type(screen.getByLabelText('Input'), '2 and 3')
    await user.click(run)

    expect(onRun).toHaveBeenCalledWith('2 and 3')
  })

  it('asks for a publish first when nothing is published', async () => {
    const onPublish = vi.fn()
    const user = userEvent.setup()
    render(<RunPanel {...props({ publishState: 'none', onPublish })} />)

    expect(screen.getByRole('button', { name: 'Run' })).toBeDisabled()
    await user.click(screen.getByRole('button', { name: 'Publish' }))

    expect(onPublish).toHaveBeenCalled()
  })

  it('says which version runs when the canvas has moved on, and still allows a run', async () => {
    const user = userEvent.setup()
    render(<RunPanel {...props({ publishState: 'changed', publishedVersion: 3 })} />)

    expect(screen.getByText(/Runs use version 3/)).toBeInTheDocument()
    await user.type(screen.getByLabelText('Input'), 'x')
    expect(screen.getByRole('button', { name: 'Run' })).toBeEnabled()
  })

  it('offers Cancel instead of Run while a run is going', async () => {
    const onCancel = vi.fn()
    const user = userEvent.setup()
    const view = viewOf([
      ['start', { attempt: 1 }],
      ['node:start', { nodeId: 'ask' }],
    ])
    render(
      <RunPanel
        {...props({
          running: true,
          view,
          onCancel,
          watched: { id: 'r1', input: 'hi', version: 2 },
        })}
      />,
    )

    expect(screen.queryByRole('button', { name: 'Run' })).not.toBeInTheDocument()
    expect(document.querySelector('.run-badge')).toHaveTextContent('Running')
    await user.click(screen.getByRole('button', { name: /Cancel run/ }))

    expect(onCancel).toHaveBeenCalled()
  })

  it('shows steps, tool calls, the result and the tokens of a finished run', () => {
    const view = viewOf([
      ['start', { attempt: 1 }],
      ['node:start', { nodeId: 'ask' }],
      ['message', { nodeId: 'ask', text: 'Seven.' }],
      ['tool:start', { id: 't1', nodeId: 'ask', name: 'add', input: { a: 2 } }],
      ['tool:end', { id: 't1', nodeId: 'ask', name: 'add', ok: true, summary: '7' }],
      ['usage', { inputTokens: 1200, outputTokens: 30 }],
      ['node:end', { nodeId: 'ask', output: 'Seven.' }],
      ['done', { status: 'succeeded', output: 'Total 7', error: null }],
    ])
    render(<RunPanel {...props({ view, watched: { id: 'r1', input: '2 and 3', version: 2 } })} />)

    expect(document.querySelector('.run-badge')).toHaveTextContent('Succeeded')
    expect(screen.getByText('Ask the model')).toBeInTheDocument()
    expect(screen.getByText('Seven.')).toBeInTheDocument()
    expect(screen.getByText('add')).toBeInTheDocument()
    expect(screen.getByText('{"a":2}')).toBeInTheDocument()
    expect(screen.getByText('Total 7')).toBeInTheDocument()
    expect(screen.getByText(/1,200 tokens in/)).toBeInTheDocument()
  })

  it('shows model and tool output as plain text, never as markup', () => {
    const attack = '<img src=x onerror="alert(1)"><script>alert(2)</script>'
    const view = viewOf([
      ['node:start', { nodeId: 'ask' }],
      ['message', { nodeId: 'ask', text: attack }],
      ['done', { status: 'succeeded', output: attack, error: null }],
    ])
    const { container } = render(
      <RunPanel {...props({ view, watched: { id: 'r1', input: 'x', version: 1 } })} />,
    )

    expect(container.querySelector('img, script')).toBeNull()
    expect(screen.getAllByText(attack)).toHaveLength(2)
  })

  it('shows a failure with the step that failed', () => {
    const view = viewOf([
      ['node:start', { nodeId: 'ask' }],
      ['done', { status: 'failed', output: null, error: "The server's model key was rejected." }],
    ])
    render(<RunPanel {...props({ view, watched: { id: 'r1', input: 'x', version: 1 } })} />)

    expect(document.querySelector('.run-badge')).toHaveTextContent('Failed')
    expect(screen.getByRole('alert')).toHaveTextContent("The server's model key was rejected.")
  })

  it('lists what stops a publish and selects the step it names', async () => {
    const onSelectIssue = vi.fn()
    const user = userEvent.setup()
    render(
      <RunPanel
        {...props({
          issues: [{ nodeId: 'ask', message: '"Agent" needs a model.' }],
          onSelectIssue,
        })}
      />,
    )

    await user.click(screen.getByRole('button', { name: '"Agent" needs a model.' }))

    expect(onSelectIssue).toHaveBeenCalledWith('ask')
  })

  it('opens a past run from the history', async () => {
    const onOpen = vi.fn()
    const past = {
      id: 'r9',
      status: 'failed',
      version: 1,
      input: 'x',
      createdAt: new Date().toISOString(),
    } as FlowRunItem
    const user = userEvent.setup()
    render(<RunPanel {...props({ history: [past], onOpen })} />)

    await user.click(screen.getByRole('button', { name: /Failed/ }))

    expect(onOpen).toHaveBeenCalledWith(past)
  })
})
