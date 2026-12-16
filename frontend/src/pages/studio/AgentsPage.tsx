import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { PROVIDER_LABELS } from '../../../shared/constants'
import { api, apiErrorMessage } from '../../api/client'
import { endpoints } from '../../api/endpoints'
import type { Agent, AgentPage } from '../../api/types'
import { BotIcon, PlusIcon } from '../../components/ui/icons'
import { EmptyState, PageHeader } from '../../components/ui/PageHeader'
import { formatRelative, plural } from '../../lib/format'
import { usePermission } from '../../lib/usePermission'

type LoadState =
  | { status: 'loading' }
  | { status: 'error'; message: string }
  | { status: 'ready'; agents: Agent[]; nextCursor: string | null }

export default function AgentsPage() {
  const readOnly = !usePermission('build')
  const navigate = useNavigate()
  const [state, setState] = useState<LoadState>({ status: 'loading' })
  const [loadingMore, setLoadingMore] = useState(false)

  const load = useCallback((signal?: AbortSignal) => {
    setState({ status: 'loading' })
    api
      .get<AgentPage>(endpoints.agents.list(), signal)
      .then((data) =>
        setState({ status: 'ready', agents: data.agents, nextCursor: data.nextCursor }),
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
      const data = await api.get<AgentPage>(endpoints.agents.list({ cursor: state.nextCursor }))
      setState({
        status: 'ready',
        agents: [...state.agents, ...data.agents],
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

  return (
    <div className="page">
      <PageHeader
        eyebrow="Agents"
        title="Agent library"
        subtitle="Reusable personas: a model, a system prompt and a set of tools."
        actions={
          readOnly ? undefined : (
            <button
              type="button"
              className="btn-primary btn--inline"
              onClick={() => navigate('/studio/agents/new')}
            >
              <PlusIcon />
              New agent
            </button>
          )
        }
      />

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

      {state.status === 'ready' && state.agents.length === 0 && (
        <EmptyState
          icon={<BotIcon size={28} />}
          title="No agents yet"
          description="An agent packages a model, a system prompt and the tools it can use. Create one, then wire it into a workflow."
          action={
            readOnly ? undefined : (
              <button
                type="button"
                className="btn-primary btn--inline"
                onClick={() => navigate('/studio/agents/new')}
              >
                <PlusIcon />
                Create your first agent
              </button>
            )
          }
        />
      )}

      {state.status === 'ready' && state.agents.length > 0 && (
        <div className="entity-grid">
          {state.agents.map((agent) => (
            <Link to={`/studio/agents/${agent.id}`} className="entity-card" key={agent.id}>
              <div className="entity-card__top">
                <span className="entity-card__icon" aria-hidden="true">
                  <BotIcon />
                </span>
                <span className="badge badge--blue">
                  {PROVIDER_LABELS[agent.provider]} · {agent.model}
                </span>
              </div>
              <h2 className="entity-card__title">{agent.name}</h2>
              <p className="entity-card__desc">{agent.description || 'No description yet.'}</p>
              <p className="entity-card__meta">
                {plural(agent.tools.length, 'tool')} · Updated {formatRelative(agent.updatedAt)}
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
