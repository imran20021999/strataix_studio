import type { FlowRunItem } from '../../api/types'
import { formatRelative } from '../../lib/format'

const STATUS_LABEL: Record<FlowRunItem['status'], string> = {
  queued: 'Waiting',
  running: 'Running',
  succeeded: 'Succeeded',
  failed: 'Failed',
  cancelled: 'Cancelled',
  needs_review: 'Needs review',
}

/** Past runs of the flow. Choosing one replays its events. */
export function RunHistory({
  runs,
  selectedId,
  hasMore,
  onOpen,
  onLoadMore,
}: {
  runs: FlowRunItem[]
  selectedId: string | undefined
  hasMore: boolean
  onOpen: (run: FlowRunItem) => void
  onLoadMore: () => void
}) {
  if (runs.length === 0) return null
  return (
    <div className="wf-run__history">
      <p className="wf-panel__title">Runs</p>
      <ul>
        {runs.map((run) => (
          <li key={run.id}>
            <button
              type="button"
              className={`wf-run__history-item${run.id === selectedId ? ' is-selected' : ''}`}
              aria-current={run.id === selectedId}
              onClick={() => onOpen(run)}
            >
              <span className={`run-dot run-dot--${run.status}`} aria-hidden="true" />
              <span>{STATUS_LABEL[run.status]}</span>
              <span className="wf-run__history-time">
                v{run.version} · {formatRelative(run.createdAt)}
              </span>
            </button>
          </li>
        ))}
      </ul>
      {hasMore && (
        <button type="button" className="link-button" onClick={onLoadMore}>
          Show more
        </button>
      )}
    </div>
  )
}
