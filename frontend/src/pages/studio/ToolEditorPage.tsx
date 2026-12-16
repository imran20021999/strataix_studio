import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { api, apiErrorMessage } from '../../api/client'
import { endpoints } from '../../api/endpoints'
import type { CustomTool } from '../../api/types'
import { ArrowLeftIcon } from '../../components/ui/icons'
import { PageHeader } from '../../components/ui/PageHeader'
import HttpToolEditor from './HttpToolEditor'
import SimpleToolEditor from './SimpleToolEditor'

function KindChooser() {
  const navigate = useNavigate()
  return (
    <div className="page">
      <PageHeader
        eyebrow="Tools / New"
        title="What kind of tool?"
        subtitle="Pick how the agent will use it. The kind cannot be changed later."
        actions={
          <Link to="/studio/tools" className="btn-ghost btn--inline">
            <ArrowLeftIcon />
            Tools
          </Link>
        }
      />
      <div className="entity-grid">
        <button
          type="button"
          className="entity-card"
          onClick={() => navigate('/studio/tools/new?kind=http', { replace: true })}
        >
          <h3 className="entity-card__title">HTTP API</h3>
          <p className="entity-card__desc">
            Call any API with a method, headers and a JSON body filled in by the model.
          </p>
        </button>
        <button
          type="button"
          className="entity-card"
          onClick={() => navigate('/studio/tools/new?kind=knowledge', { replace: true })}
        >
          <h3 className="entity-card__title">Knowledge base</h3>
          <p className="entity-card__desc">
            Upload PDFs, Word files, text or web pages. The agent searches them for answers.
          </p>
        </button>
        <button
          type="button"
          className="entity-card"
          onClick={() => navigate('/studio/tools/new?kind=agent', { replace: true })}
        >
          <h3 className="entity-card__title">Another agent</h3>
          <p className="entity-card__desc">
            Let an agent hand a task to one of your other agents and use its answer.
          </p>
        </button>
        <button
          type="button"
          className="entity-card"
          onClick={() => navigate('/studio/tools/new?kind=mcp', { replace: true })}
        >
          <h3 className="entity-card__title">MCP server</h3>
          <p className="entity-card__desc">
            Connect a Model Context Protocol server and give agents every tool it offers.
          </p>
        </button>
      </div>
    </div>
  )
}

/** Picks the editor for a tool's kind; saved tools are loaded once here. */
export default function ToolEditorPage() {
  const { id = 'new' } = useParams()
  const [search] = useSearchParams()
  const isNew = id === 'new'
  const [tool, setTool] = useState<CustomTool | null>(null)
  const [loading, setLoading] = useState(!isNew)
  const [loadError, setLoadError] = useState<string | null>(null)

  useEffect(() => {
    if (isNew) {
      setTool(null)
      setLoading(false)
      return
    }
    const controller = new AbortController()
    setLoading(true)
    setLoadError(null)
    api
      .get<{ tool: CustomTool }>(endpoints.tools.detail(id), controller.signal)
      .then((data) => {
        setTool(data.tool)
        setLoading(false)
      })
      .catch((error) => {
        if (error instanceof DOMException && error.name === 'AbortError') return
        setLoadError(apiErrorMessage(error))
        setLoading(false)
      })
    return () => controller.abort()
  }, [id, isNew])

  if (loading) {
    return (
      <div className="page">
        <div className="editor-skeleton" role="status" aria-label="Loading tool" />
      </div>
    )
  }

  if (loadError) {
    return (
      <div className="page">
        <div className="inline-error" role="alert">
          <p>{loadError}</p>
          <Link to="/studio/tools" className="btn-ghost btn--inline">
            Back to tools
          </Link>
        </div>
      </div>
    )
  }

  if (isNew) {
    const kind = search.get('kind')
    if (kind === 'http') return <HttpToolEditor key="new-http" tool={null} />
    if (kind === 'knowledge' || kind === 'agent' || kind === 'mcp')
      return <SimpleToolEditor key={`new-${kind}`} kind={kind} tool={null} />
    return <KindChooser />
  }

  if (tool?.kind === 'knowledge' || tool?.kind === 'agent' || tool?.kind === 'mcp')
    return <SimpleToolEditor key={tool.id} kind={tool.kind} tool={tool} />
  return <HttpToolEditor key={tool?.id ?? id} tool={tool} />
}
