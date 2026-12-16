import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api, apiErrorMessage } from '../../api/client'
import { endpoints } from '../../api/endpoints'
import type { Workflow, WorkflowPage } from '../../api/types'
import { PlusIcon, WorkflowIcon } from '../../components/ui/icons'
import { EmptyState, PageHeader } from '../../components/ui/PageHeader'
import { formatRelative, plural } from '../../lib/format'
import { usePermission } from '../../lib/usePermission'

type LoadState =
  | { status: 'loading' }
  | { status: 'error'; message: string }
  | { status: 'ready'; workflows: Workflow[]; nextCursor: string | null }

export default function WorkflowsPage() {
  const readOnly = !usePermission('build')
  const navigate = useNavigate()
  const [state, setState] = useState<LoadState>({ status: 'loading' })
  const [loadingMore, setLoadingMore] = useState(false)
  const [creating, setCreating] = useState(false)
  const [createError, setCreateError] = useState<string | null>(null)

  const load = useCallback((signal?: AbortSignal) => {
    setState({ status: 'loading' })
    api
      .get<WorkflowPage>(endpoints.workflows.list(), signal)
      .then((data) =>
        setState({ status: 'ready', workflows: data.workflows, nextCursor: data.nextCursor }),
      )
      .catch((error) => {
        if (error instanceof DOMException && error.name === 'AbortError') return
        setState({ status: 'error', message: apiErrorMessage(error) })
      })
  }, [])

  async function loadMore() {
    if (state.status !== 'ready' || !state.nextCursor || loadingMore) return
    setLoadingMore(true)
    try {
      const data = await api.get<WorkflowPage>(
        endpoints.workflows.list({ cursor: state.nextCursor }),
      )
      setState({
        status: 'ready',
        workflows: [...state.workflows, ...data.workflows],
        nextCursor: data.nextCursor,
      })
    } catch (error) {
      setState({ status: 'error', message: apiErrorMessage(error) })
    } finally {
      setLoadingMore(false)
    }
  }

  useEffect(() => {
    const controller = new AbortController()
    load(controller.signal)
    return () => controller.abort()
  }, [load])

  async function createWorkflow() {
    if (creating) return
    setCreating(true)
    setCreateError(null)
    try {
      const response = await api.post<{ workflow: Workflow }>(endpoints.workflows.create, {
        name: 'Untitled workflow',
      })
      navigate(`/studio/workflows/${response.workflow.id}`)
    } catch (error) {
      setCreateError(apiErrorMessage(error))
      setCreating(false)
    }
  }

  return (
    <div className="page">
      <PageHeader
        eyebrow="Workflows"
        title="Workflows"
        subtitle="Compose agents and tools on a canvas, then run the graph."
        actions={
          readOnly ? undefined : (
            <button
              type="button"
              className="btn-primary btn--inline"
              onClick={createWorkflow}
              disabled={creating}
            >
              <PlusIcon />
              {creating ? 'Creating…' : 'New workflow'}
            </button>
          )
        }
      />

      {createError && (
        <div className="inline-error" role="alert">
          <p>{createError}</p>
        </div>
      )}

      {state.status === 'loading' && (
        <div className="entity-grid" aria-hidden="true">
          {[0, 1, 2].map((index) => (
            <div className="entity-card skeleton" key={index} />
          ))}
        </div>
      )}

      {state.status === 'error' && (
        <div className="inline-error" role="alert">
          <p>{state.message}</p>
          <button type="button" className="btn-ghost btn--inline" onClick={() => load()}>
            Try again
          </button>
        </div>
      )}

      {state.status === 'ready' && state.workflows.length === 0 && (
        <EmptyState
          icon={<WorkflowIcon size={28} />}
          title="No workflows yet"
          description="A workflow is a graph of agents, tools and outputs. Start one, then drag nodes onto the canvas."
          action={
            readOnly ? undefined : (
              <button type="button" className="btn-primary btn--inline" onClick={createWorkflow}>
                <PlusIcon />
                Create your first workflow
              </button>
            )
          }
        />
      )}

      {state.status === 'ready' && state.workflows.length > 0 && (
        <div className="entity-grid">
          {state.workflows.map((workflow) => (
            <Link to={`/studio/workflows/${workflow.id}`} className="entity-card" key={workflow.id}>
              <div className="entity-card__top">
                <span className="entity-card__icon" aria-hidden="true">
                  <WorkflowIcon />
                </span>
                <span className="badge">{plural(workflow.nodeCount, 'node')}</span>
              </div>
              <h2 className="entity-card__title">{workflow.name}</h2>
              <p className="entity-card__desc">{workflow.description || 'No description yet.'}</p>
              <p className="entity-card__meta">
                {workflow.nodeCount === 0 ? 'Empty canvas' : plural(workflow.nodeCount, 'node')} ·
                Updated {formatRelative(workflow.updatedAt)}
              </p>
            </Link>
          ))}
        </div>
      )}

      {state.status === 'ready' && state.nextCursor && (
        <div className="load-more">
          <button
            type="button"
            className="btn-ghost btn--inline"
            onClick={() => void loadMore()}
            disabled={loadingMore}
          >
            {loadingMore ? 'Loading…' : 'Load more'}
          </button>
        </div>
      )}
    </div>
  )
}
