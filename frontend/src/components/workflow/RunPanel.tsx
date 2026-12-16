import { useState } from 'react'
import type { FlowRunItem } from '../../api/types'
import type { RunView } from '../../workflow/runView'
import type { PublishState } from '../../workflow/useFlowPublish'
import type { Watched } from '../../workflow/useFlowRun'
import type { GraphIssue } from '../../workflow/validate'
import { PlayIcon, SpinnerIcon, XIcon } from '../ui/icons'
import { RunHistory } from './RunHistory'
import { RunSteps } from './RunSteps'

const STATUS_LABEL: Record<RunView['status'], string> = {
  queued: 'Waiting for a worker',
  running: 'Running',
  succeeded: 'Succeeded',
  failed: 'Failed',
  cancelled: 'Cancelled',
  needs_review: 'Needs review',
}

export function RunPanel({
  publishState,
  publishedVersion,
  watched,
  view,
  running,
  starting,
  error,
  issues,
  history,
  hasMore,
  labels,
  onRun,
  onPublish,
  onCancel,
  onClear,
  onOpen,
  onLoadMore,
  onSelectIssue,
}: {
  publishState: PublishState
  publishedVersion: number | null
  watched: Watched | null
  view: RunView
  running: boolean
  starting: boolean
  error: string | null
  issues: GraphIssue[]
  history: FlowRunItem[]
  hasMore: boolean
  labels: Record<string, string>
  onRun: (input: string) => void
  onPublish: () => void
  onCancel: () => void
  onClear: () => void
  onOpen: (run: FlowRunItem) => void
  onLoadMore: () => void
  onSelectIssue: (nodeId?: string) => void
}) {
  const [input, setInput] = useState('')
  const canRun = publishState === 'current' || publishState === 'changed'

  return (
    <section className="wf-run" aria-label="Run panel">
      <div className="wf-run__head">
        <div className="wf-run__status">
          {watched ? (
            <span className={`run-badge run-badge--${view.status}`}>
              {running && <SpinnerIcon size={12} />}
              {STATUS_LABEL[view.status]}
            </span>
          ) : (
            <span className="run-badge run-badge--idle">Ready</span>
          )}
          {watched && !running && (
            <button type="button" className="link-button" onClick={onClear}>
              Clear
            </button>
          )}
        </div>
        <div className="wf-run__actions">
          {running ? (
            <button type="button" className="btn-ghost btn--inline" onClick={onCancel}>
              <XIcon />
              Cancel run
            </button>
          ) : (
            <button
              type="button"
              className="btn-primary btn--inline"
              onClick={() => onRun(input)}
              disabled={!canRun || starting || input.trim() === ''}
            >
              {starting ? <SpinnerIcon size={12} /> : <PlayIcon />}
              Run
            </button>
          )}
        </div>
      </div>

      <div className="wf-run__input field">
        <label className="field__label" htmlFor="run-input">
          Input
        </label>
        <textarea
          id="run-input"
          className="textarea"
          rows={2}
          maxLength={20_000}
          value={input}
          onChange={(event) => setInput(event.target.value)}
          placeholder="The text the Input step passes on"
        />
      </div>

      {publishState === 'none' && (
        <p className="wf-run__note">
          Publish this flow to run it.{' '}
          <button type="button" className="link-button" onClick={onPublish}>
            Publish
          </button>
        </p>
      )}
      {publishState === 'changed' && (
        <p className="wf-run__note">
          Runs use version {publishedVersion}, which differs from the canvas.{' '}
          <button type="button" className="link-button" onClick={onPublish}>
            Publish changes
          </button>
        </p>
      )}
      {error && (
        <p className="wf-run__error" role="alert">
          {error}
        </p>
      )}
      {issues.length > 0 && (
        <div className="wf-run__issues" role="alert">
          <p className="wf-run__issues-title">Fix these before publishing</p>
          <ul>
            {issues.map((issue) => (
              <li key={`${issue.nodeId ?? 'issue'}-${issue.message}`}>
                <button
                  type="button"
                  className="link-button"
                  onClick={() => onSelectIssue(issue.nodeId)}
                >
                  {issue.message}
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className="wf-run__body">
        {watched ? (
          <div>
            <p className="wf-run__given">
              Input: <span>{watched.input}</span>
              {watched.version !== null && ` · version ${watched.version}`}
            </p>
            <RunSteps view={view} labels={labels} />
          </div>
        ) : (
          <p className="wf-run__placeholder">
            Run the published flow to watch it work here. Steps, tool calls and the result appear as
            they happen.
          </p>
        )}
        <RunHistory
          runs={history}
          selectedId={watched?.id}
          hasMore={hasMore}
          onOpen={onOpen}
          onLoadMore={onLoadMore}
        />
      </div>
    </section>
  )
}
