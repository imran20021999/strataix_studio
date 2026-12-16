import { useCallback, useEffect, useState } from 'react'
import { FALLBACK_PROVIDERS } from '../../../shared/constants'
import { api, apiErrorMessage } from '../../api/client'
import { endpoints } from '../../api/endpoints'
import type { Connection, ProviderId } from '../../api/types'
import { KeyDialog } from '../../components/connections/KeyDialog'
import { McpToolsCheck } from '../../components/connections/McpToolsCheck'
import { ServerDialog } from '../../components/connections/ServerDialog'
import { PlusIcon } from '../../components/ui/icons'
import { ConfirmDialog } from '../../components/ui/Modal'
import { PageHeader } from '../../components/ui/PageHeader'
import { loadConnections } from '../../lib/connections'
import { usePermission } from '../../lib/usePermission'

type LoadState =
  | { status: 'loading' }
  | { status: 'error'; message: string }
  | { status: 'ready'; connections: Connection[] }

type Dialog =
  | { type: 'key'; provider: ProviderId; label: string; existing: Connection | null }
  | { type: 'server'; existing: Connection | null }
  | { type: 'delete'; connection: Connection }
  | null

export default function ConnectionsPage() {
  const canManage = usePermission('manage')
  const [state, setState] = useState<LoadState>({ status: 'loading' })
  const [dialog, setDialog] = useState<Dialog>(null)
  const [deleting, setDeleting] = useState(false)
  const [deleteError, setDeleteError] = useState<string | null>(null)

  const load = useCallback((signal?: AbortSignal) => {
    loadConnections(signal)
      .then((connections) => setState({ status: 'ready', connections }))
      .catch((error) => {
        if (error instanceof DOMException && error.name === 'AbortError') return
        setState({ status: 'error', message: apiErrorMessage(error) })
      })
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    load(controller.signal)
    return () => controller.abort()
  }, [load])

  function handleSaved() {
    setDialog(null)
    load()
  }

  async function handleDelete(connection: Connection) {
    setDeleting(true)
    setDeleteError(null)
    try {
      await api.delete(endpoints.connections.detail(connection.id))
      load()
    } catch (error) {
      setDeleteError(apiErrorMessage(error))
    } finally {
      setDeleting(false)
      setDialog(null)
    }
  }

  const connections = state.status === 'ready' ? state.connections : []
  const servers = connections.filter((connection) => connection.kind === 'mcp')

  return (
    <div className="page">
      <PageHeader
        eyebrow="Connections"
        title="Connections"
        subtitle="Your workspace's model keys and MCP servers. Keys and header values are encrypted and never shown again."
      />

      {state.status === 'error' && (
        <div className="inline-error" role="alert">
          <p>{state.message}</p>
          <button type="button" className="btn-ghost btn--inline" onClick={() => load()}>
            Try again
          </button>
        </div>
      )}
      {deleteError && (
        <div className="inline-error" role="alert">
          <p>{deleteError}</p>
        </div>
      )}

      {state.status === 'ready' && (
        <>
          <section className="tools-section" aria-labelledby="keys-title">
            <h2 className="tools-section__title" id="keys-title">
              Model keys
            </h2>
            <p className="tools-section__note">
              Live agent runs use these. Knowledge tools also need the OpenAI key.
            </p>
            <div className="entity-grid">
              {FALLBACK_PROVIDERS.map((provider) => {
                const saved =
                  connections.find((connection) => connection.provider === provider.id) ?? null
                return (
                  <article
                    className="entity-card entity-card--static"
                    key={provider.id}
                    aria-label={provider.label}
                  >
                    <div className="entity-card__top">
                      <h3 className="entity-card__title">{provider.label}</h3>
                      <span className={saved ? 'badge badge--blue' : 'badge'}>
                        {saved ? 'Key saved' : 'No key'}
                      </span>
                    </div>
                    <p className="entity-card__desc">
                      {saved?.secretHint ? `Ends in ${saved.secretHint}` : ''}
                    </p>
                    {canManage && (
                      <div className="connection-actions">
                        <button
                          type="button"
                          className="btn-ghost btn--inline"
                          onClick={() =>
                            setDialog({
                              type: 'key',
                              provider: provider.id,
                              label: provider.label,
                              existing: saved,
                            })
                          }
                        >
                          {saved ? 'Replace key' : 'Add key'}
                        </button>
                        {saved && (
                          <button
                            type="button"
                            className="btn-ghost btn--inline btn--danger-text"
                            onClick={() => setDialog({ type: 'delete', connection: saved })}
                          >
                            Remove
                          </button>
                        )}
                      </div>
                    )}
                  </article>
                )
              })}
            </div>
          </section>

          <section className="tools-section" aria-labelledby="servers-title">
            <h2 className="tools-section__title" id="servers-title">
              MCP servers
            </h2>
            {canManage && (
              <div className="connection-actions">
                <button
                  type="button"
                  className="btn-primary btn--inline"
                  onClick={() => setDialog({ type: 'server', existing: null })}
                >
                  <PlusIcon />
                  Add MCP server
                </button>
              </div>
            )}
            {servers.length === 0 && (
              <p className="tools-section__note">
                No servers yet. Add one, then create an MCP tool that uses it.
              </p>
            )}
            <div className="entity-grid">
              {servers.map((server) => (
                <article
                  className="entity-card entity-card--static"
                  key={server.id}
                  aria-label={server.name}
                >
                  <div className="entity-card__top">
                    <h3 className="entity-card__title">{server.name}</h3>
                    <span className="badge">MCP</span>
                  </div>
                  <p className="entity-card__desc">{server.url}</p>
                  <p className="entity-card__desc">
                    {server.headerNames.length > 0
                      ? `Headers: ${server.headerNames.join(', ')}`
                      : 'No headers'}
                  </p>
                  <McpToolsCheck key={server.updatedAt} connectionId={server.id} />
                  {canManage && (
                    <div className="connection-actions">
                      <button
                        type="button"
                        className="btn-ghost btn--inline"
                        onClick={() => setDialog({ type: 'server', existing: server })}
                      >
                        Edit
                      </button>
                      <button
                        type="button"
                        className="btn-ghost btn--inline btn--danger-text"
                        onClick={() => setDialog({ type: 'delete', connection: server })}
                      >
                        Remove
                      </button>
                    </div>
                  )}
                </article>
              ))}
            </div>
          </section>
        </>
      )}

      {dialog?.type === 'key' && (
        <KeyDialog
          provider={dialog.provider}
          label={dialog.label}
          existing={dialog.existing}
          onSaved={handleSaved}
          onClose={() => setDialog(null)}
        />
      )}
      {dialog?.type === 'server' && (
        <ServerDialog
          existing={dialog.existing}
          onSaved={handleSaved}
          onClose={() => setDialog(null)}
        />
      )}
      {dialog?.type === 'delete' && (
        <ConfirmDialog
          title={`Remove ${dialog.connection.name}?`}
          message="The saved secret is deleted. This cannot be undone."
          confirmLabel="Remove"
          busy={deleting}
          onConfirm={() => void handleDelete(dialog.connection)}
          onCancel={() => setDialog(null)}
        />
      )}
    </div>
  )
}
