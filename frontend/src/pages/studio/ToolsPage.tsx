import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { TOOL_IDS, TOOL_LABELS } from '../../../shared/constants'
import { api, apiErrorMessage } from '../../api/client'
import { endpoints } from '../../api/endpoints'
import type { CustomTool, CustomToolPage } from '../../api/types'
import { PlusIcon, ToolIcon } from '../../components/ui/icons'
import { EmptyState, PageHeader } from '../../components/ui/PageHeader'
import { formatRelative, plural } from '../../lib/format'
import { usePermission } from '../../lib/usePermission'

const KIND_LABEL: Partial<Record<CustomTool['kind'], string>> = {
  knowledge: 'Knowledge',
  agent: 'Agent',
  mcp: 'MCP',
}

type LoadState =
  | { status: 'loading' }
  | { status: 'error'; message: string }
  | { status: 'ready'; tools: CustomTool[]; nextCursor: string | null }

export default function ToolsPage() {
  const readOnly = !usePermission('build')
  const navigate = useNavigate()
  const [state, setState] = useState<LoadState>({ status: 'loading' })
  const [loadingMore, setLoadingMore] = useState(false)

  const load = useCallback((signal?: AbortSignal) => {
    setState({ status: 'loading' })
    api
      .get<CustomToolPage>(endpoints.tools.list(), signal)
      .then((data) => setState({ status: 'ready', tools: data.tools, nextCursor: data.nextCursor }))
      .catch((error) => {
        if (error instanceof DOMException && error.name === 'AbortError') return
        setState({ status: 'error', message: apiErrorMessage(error) })
      })
  }, [])

  async function loadMore() {
    if (state.status !== 'ready' || !state.nextCursor || loadingMore) return
    setLoadingMore(true)
    try {
      const data = await api.get<CustomToolPage>(endpoints.tools.list({ cursor: state.nextCursor }))
      setState({
        status: 'ready',
        tools: [...state.tools, ...data.tools],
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
        eyebrow="Tools"
        title="Tool library"
        subtitle="Tools your agents can use during a run — HTTP APIs and knowledge bases — plus the built-in tools."
        actions={
          readOnly ? undefined : (
            <button
              type="button"
              className="btn-primary btn--inline"
              onClick={() => navigate('/studio/tools/new')}
            >
              <PlusIcon />
              New tool
            </button>
          )
        }
      />

      <section className="tools-section" aria-labelledby="custom-tools-title">
        <h2 className="tools-section__title" id="custom-tools-title">
          Your tools
        </h2>

        {state.status === 'loading' && (
          <div className="entity-grid" aria-hidden="true">
            {[0, 1].map((index) => (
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

        {state.status === 'ready' && state.tools.length === 0 && (
          <EmptyState
            icon={<ToolIcon size={28} />}
            title="No tools yet"
            description="A tool is something an agent can use during a run: an HTTP API it can call, or a knowledge base of your documents it can search."
            action={
              readOnly ? undefined : (
                <button
                  type="button"
                  className="btn-primary btn--inline"
                  onClick={() => navigate('/studio/tools/new')}
                >
                  <PlusIcon />
                  Create your first tool
                </button>
              )
            }
          />
        )}

        {state.status === 'ready' && state.tools.length > 0 && (
          <div className="entity-grid">
            {state.tools.map((tool) => (
              <Link to={`/studio/tools/${tool.id}`} className="entity-card" key={tool.id}>
                <div className="entity-card__top">
                  <span className="entity-card__icon" aria-hidden="true">
                    <ToolIcon />
                  </span>
                  <span className="badge badge--blue">{KIND_LABEL[tool.kind] ?? tool.method}</span>
                </div>
                <h3 className="entity-card__title">{tool.name}</h3>
                <p className="entity-card__desc">{tool.description}</p>
                <p className="entity-card__meta">
                  {tool.kind === 'http'
                    ? plural(tool.parameters.length, 'input')
                    : tool.kind === 'knowledge'
                      ? 'Documents'
                      : tool.kind === 'mcp'
                        ? 'MCP server'
                        : 'Calls an agent'}{' '}
                  · Updated {formatRelative(tool.updatedAt)}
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
      </section>

      <section className="tools-section" aria-labelledby="builtin-tools-title">
        <h2 className="tools-section__title" id="builtin-tools-title">
          Built in
        </h2>
        <p className="tools-section__note">
          Provided by the server. They can be enabled on an agent but not edited here.
        </p>
        <div className="entity-grid">
          {TOOL_IDS.map((tool) => (
            <div className="entity-card entity-card--static" key={tool}>
              <div className="entity-card__top">
                <span className="entity-card__icon" aria-hidden="true">
                  <ToolIcon />
                </span>
                <span className="badge">Built in</span>
              </div>
              <h3 className="entity-card__title">{TOOL_LABELS[tool]}</h3>
              <p className="entity-card__meta">{tool}</p>
            </div>
          ))}
        </div>
      </section>
    </div>
  )
}
