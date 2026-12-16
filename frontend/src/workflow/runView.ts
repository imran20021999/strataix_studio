import type { FlowRun, FlowRunStatus } from '../api/types'
import type { RunState } from './types'

export type ToolView = { id: string; name: string; input?: unknown; ok?: boolean; summary?: string }

/** What one step of the flow has done so far. */
export type StepView = {
  nodeId: string
  state: RunState
  texts: string[]
  tools: ToolView[]
  output?: string
}

/** Everything the run screen shows, built from the run's events. */
export type RunView = {
  status: FlowRunStatus
  steps: StepView[]
  output: string | null
  error: string | null
  tokensIn: number
  tokensOut: number
  // How many times a worker has started the run; more than one means it was picked up again.
  attempts: number
  lastSeq: number
}

export type StoredRunEvent = { id: number; type: string; data: unknown }

export const EMPTY_VIEW: RunView = {
  status: 'queued',
  steps: [],
  output: null,
  error: null,
  tokensIn: 0,
  tokensOut: 0,
  attempts: 0,
  lastSeq: 0,
}

export const FINISHED: readonly FlowRunStatus[] = [
  'succeeded',
  'failed',
  'cancelled',
  'needs_review',
]

export function isFinished(status: FlowRunStatus): boolean {
  return FINISHED.includes(status)
}

type Fields = Record<string, unknown>

function fields(data: unknown): Fields {
  return data && typeof data === 'object' ? (data as Fields) : {}
}

function text(value: unknown): string | undefined {
  return typeof value === 'string' ? value : undefined
}

function withStep(view: RunView, nodeId: string, change: (step: StepView) => StepView): RunView {
  const found = view.steps.some((step) => step.nodeId === nodeId)
  const steps = found
    ? view.steps.map((step) => (step.nodeId === nodeId ? change(step) : step))
    : [...view.steps, change({ nodeId, state: 'running', texts: [], tools: [] })]
  return { ...view, steps }
}

function withTool(step: StepView, tool: ToolView): StepView {
  const found = step.tools.some((item) => item.id === tool.id)
  const tools = found
    ? step.tools.map((item) => (item.id === tool.id ? { ...item, ...tool } : item))
    : [...step.tools, tool]
  return { ...step, tools }
}

function finish(view: RunView, data: Fields): RunView {
  const status = (text(data.status) ?? 'failed') as FlowRunStatus
  const open: RunState = status === 'cancelled' ? 'cancelled' : 'failed'
  return {
    ...view,
    status,
    output: text(data.output) ?? null,
    error: text(data.error) ?? null,
    steps: view.steps.map((step) => (step.state === 'running' ? { ...step, state: open } : step)),
  }
}

function apply(view: RunView, type: string, data: Fields): RunView {
  const nodeId = text(data.nodeId) ?? ''
  switch (type) {
    case 'start':
      return { ...view, status: 'running', attempts: Number(data.attempt) || view.attempts + 1 }
    case 'status':
      return { ...view, status: (text(data.status) ?? view.status) as FlowRunStatus }
    case 'node:start':
      // After a crash the step starts again; what the earlier attempt showed is replaced.
      return withStep(
        { ...view, steps: view.steps.filter((step) => step.nodeId !== nodeId) },
        nodeId,
        (step) => step,
      )
    case 'node:end':
      return withStep(view, nodeId, (step) => ({
        ...step,
        state: 'done',
        output: text(data.output),
      }))
    case 'message':
      return withStep(view, nodeId, (step) => ({
        ...step,
        texts: [...step.texts, text(data.text) ?? ''],
      }))
    case 'tool:start':
      return withStep(view, nodeId, (step) =>
        withTool(step, { id: text(data.id) ?? '', name: text(data.name) ?? '', input: data.input }),
      )
    case 'tool:end':
      return withStep(view, nodeId, (step) =>
        withTool(step, {
          id: text(data.id) ?? '',
          name: text(data.name) ?? '',
          ok: data.ok === true,
          summary: text(data.summary),
        }),
      )
    case 'usage':
      return {
        ...view,
        tokensIn: Number(data.inputTokens) || 0,
        tokensOut: Number(data.outputTokens) || 0,
      }
    case 'done':
      return finish(view, data)
    default:
      return view
  }
}

/** Adds one event. An event that was already seen (a reconnect can repeat one) changes nothing. */
export function applyEvent(view: RunView, event: StoredRunEvent): RunView {
  if (event.id <= view.lastSeq) return view
  return { ...apply(view, event.type, fields(event.data)), lastSeq: event.id }
}

/** The run's own record, used when its events cannot be read (they were seen, or refused). */
export function settle(view: RunView, run: FlowRun): RunView {
  if (!isFinished(run.status)) return { ...view, status: run.status }
  return finish(
    { ...view, tokensIn: run.tokensIn, tokensOut: run.tokensOut },
    { status: run.status, output: run.output, error: run.error },
  )
}

/** Which state each step of the canvas should show. */
export function nodeStates(view: RunView): Record<string, RunState> {
  const states: Record<string, RunState> = {}
  for (const step of view.steps) states[step.nodeId] = step.state
  return states
}
