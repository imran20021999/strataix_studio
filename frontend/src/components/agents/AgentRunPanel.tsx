import { useEffect, useRef, useState } from 'react'
import { PROVIDER_LABELS } from '../../../shared/constants'
import { api, apiErrorMessage } from '../../api/client'
import { endpoints } from '../../api/endpoints'
import type { Agent, AgentRunUsage } from '../../api/types'
import type { SseFrame } from '../../lib/sse'
import { PlayIcon, XIcon } from '../ui/icons'

type Status = 'idle' | 'streaming' | 'done' | 'stopped' | 'failed'

const STATUS_LABEL: Record<Status, string> = {
  idle: 'Ready',
  streaming: 'Streaming',
  done: 'Completed',
  stopped: 'Stopped',
  failed: 'Failed',
}

/** Reuse the run-badge palette from the workflow panel. */
const BADGE: Record<Status, string> = {
  idle: 'idle',
  streaming: 'running',
  done: 'completed',
  stopped: 'cancelled',
  failed: 'failed',
}

function payload(frame: SseFrame): Record<string, unknown> | null {
  try {
    const value: unknown = JSON.parse(frame.data)
    return typeof value === 'object' && value !== null ? (value as Record<string, unknown>) : null
  } catch {
    return null
  }
}

function asUsage(frame: SseFrame): AgentRunUsage | null {
  if (frame.event !== 'usage') return null
  const data = payload(frame)
  if (typeof data?.inputTokens !== 'number' || typeof data.outputTokens !== 'number') return null
  return { inputTokens: data.inputTokens, outputTokens: data.outputTokens }
}

type ToolActivity = {
  id: string
  name: string
  status: 'running' | 'ok' | 'error'
  summary: string
}

function asToolStart(frame: SseFrame): ToolActivity | null {
  if (frame.event !== 'tool:start') return null
  const data = payload(frame)
  if (!data || typeof data.id !== 'string' || typeof data.name !== 'string') return null
  return { id: data.id, name: data.name, status: 'running', summary: '' }
}

function asToolEnd(frame: SseFrame): { id: string; ok: boolean; summary: string } | null {
  if (frame.event !== 'tool:end') return null
  const data = payload(frame)
  if (!data || typeof data.id !== 'string' || typeof data.ok !== 'boolean') return null
  return {
    id: data.id,
    ok: data.ok,
    summary: typeof data.summary === 'string' ? data.summary : '',
  }
}

export function AgentRunPanel({
  agent,
  dirty,
  providerConfigured,
}: {
  agent: Agent | null
  dirty: boolean
  providerConfigured: boolean
}) {
  const [prompt, setPrompt] = useState('')
  const [output, setOutput] = useState('')
  const [tools, setTools] = useState<ToolActivity[]>([])
  const [status, setStatus] = useState<Status>('idle')
  const [usage, setUsage] = useState<AgentRunUsage | null>(null)
  const [stopReason, setStopReason] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  const abortRef = useRef<AbortController | null>(null)
  const outputRef = useRef<HTMLDivElement>(null)

  const streaming = status === 'streaming'
  const canRun =
    agent !== null && providerConfigured && !dirty && prompt.trim().length > 0 && !streaming

  const disabledReason = !agent
    ? 'Save this agent to run it.'
    : !providerConfigured
      ? `No ${PROVIDER_LABELS[agent.provider]} key yet. Add one on the Connections page.`
      : dirty
        ? 'Save your changes to run the latest version.'
        : null

  useEffect(() => {
    const outputElement = outputRef.current
    if (outputElement && output.length > 0) {
      outputElement.scrollTop = outputElement.scrollHeight
    }
  }, [output])

  useEffect(() => () => abortRef.current?.abort(), [])

  function reset() {
    setOutput('')
    setTools([])
    setStatus('idle')
    setUsage(null)
    setStopReason(null)
    setError(null)
  }

  async function handleRun() {
    if (!canRun || !agent) return

    const controller = new AbortController()
    abortRef.current = controller
    let settled = false

    setOutput('')
    setTools([])
    setUsage(null)
    setStopReason(null)
    setError(null)
    setStatus('streaming')

    try {
      await api.stream(
        endpoints.agents.run(agent.id),
        { prompt: prompt.trim() },
        {
          signal: controller.signal,
          onEvent: (frame) => {
            const started = asToolStart(frame)
            if (started) {
              setTools((current) => [...current, started])
              return
            }
            const ended = asToolEnd(frame)
            if (ended) {
              setTools((current) =>
                current.map((tool) =>
                  tool.id === ended.id
                    ? { ...tool, status: ended.ok ? 'ok' : 'error', summary: ended.summary }
                    : tool,
                ),
              )
              return
            }
            if (frame.event === 'delta') {
              const text = payload(frame)?.text
              if (typeof text === 'string') setOutput((current) => current + text)
              return
            }
            const nextUsage = asUsage(frame)
            if (nextUsage) {
              setUsage(nextUsage)
              return
            }
            if (frame.event === 'done') {
              const data = payload(frame)
              settled = true
              if (typeof data?.stopReason === 'string') setStopReason(data.stopReason)
              if (data?.status === 'completed') {
                setStatus('done')
              } else {
                setStatus('failed')
                const detail = data?.error
                setError(
                  typeof detail === 'object' &&
                    detail !== null &&
                    typeof (detail as { message?: unknown }).message === 'string'
                    ? String((detail as { message: string }).message)
                    : 'The run failed.',
                )
              }
            }
          },
        },
      )
      if (!settled) {
        setStatus('failed')
        setError('The stream ended before the run finished.')
      }
    } catch (caught) {
      if (caught instanceof DOMException && caught.name === 'AbortError') {
        setStatus('stopped')
        return
      }
      setStatus('failed')
      setError(apiErrorMessage(caught))
    } finally {
      abortRef.current = null
    }
  }

  return (
    <section className="agent-run" aria-labelledby="agent-run-title">
      <div className="agent-run__head">
        <div>
          <p className="eyebrow">Test run</p>
          <h2 className="agent-run__title" id="agent-run-title">
            Try this agent
          </h2>
        </div>
        <span className={`run-badge run-badge--${BADGE[status]}`}>{STATUS_LABEL[status]}</span>
      </div>

      <p className="agent-run__intro">
        Uses the saved agent configuration and streams the model's reply.
        {agent && agent.tools.length > 0
          ? ' Tools run on the server when the agent calls them.'
          : ''}
      </p>

      <label className="field" htmlFor="agent-run-prompt">
        <span className="field__label">Prompt</span>
        <textarea
          id="agent-run-prompt"
          className="textarea"
          rows={3}
          maxLength={20000}
          value={prompt}
          onChange={(event) => setPrompt(event.target.value)}
          placeholder="Ask this agent something…"
          disabled={streaming}
        />
      </label>

      <div className="agent-run__actions">
        {streaming ? (
          <button
            type="button"
            className="btn-ghost btn--inline"
            onClick={() => abortRef.current?.abort()}
          >
            <XIcon />
            Stop
          </button>
        ) : (
          <button
            type="button"
            className="btn-primary btn--inline"
            onClick={() => void handleRun()}
            disabled={!canRun}
          >
            <PlayIcon />
            Run
          </button>
        )}
        {disabledReason && !streaming && <span className="agent-run__note">{disabledReason}</span>}
      </div>

      {error && (
        <p className="auth-alert" role="alert">
          {error}
        </p>
      )}

      {tools.length > 0 && (
        <ul className="agent-run__tools" aria-label="Tool calls">
          {tools.map((tool) => (
            <li key={tool.id} className={`agent-run__tool agent-run__tool--${tool.status}`}>
              <span className="agent-run__tool-name">{tool.name}</span>
              <span>
                {tool.status === 'running'
                  ? 'Running…'
                  : tool.summary || (tool.status === 'ok' ? 'OK' : 'Error')}
              </span>
            </li>
          ))}
        </ul>
      )}

      <div
        className={`agent-run__output${streaming ? ' is-streaming' : ''}`}
        role="log"
        aria-live={streaming ? 'off' : 'polite'}
        aria-busy={streaming}
        ref={outputRef}
      >
        {output ? (
          <p className="agent-run__text">{output}</p>
        ) : (
          <p className="agent-run__placeholder">The reply will appear here, token by token.</p>
        )}
      </div>

      <div className="agent-run__meta">
        {streaming && <span>Streaming…</span>}
        {status === 'stopped' && <span>Stopped — partial response kept.</span>}
        {!streaming && stopReason === 'max_tokens' && (
          <span className="agent-run__warn">
            Hit the token limit; the reply is truncated. Raise Max tokens to continue.
          </span>
        )}
        {usage && (
          <span>
            {usage.inputTokens.toLocaleString()} in · {usage.outputTokens.toLocaleString()} out
          </span>
        )}
        {output && !streaming && (
          <button type="button" className="link-button" onClick={reset}>
            Clear
          </button>
        )}
      </div>
    </section>
  )
}
