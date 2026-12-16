import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { apiErrorMessage } from '../../api/client'
import type { Connection } from '../../api/types'
import { loadConnections } from '../../lib/connections'
import { McpToolsCheck } from '../connections/McpToolsCheck'

/** Picks the saved MCP connection a tool uses. Servers and their headers live in Connections. */
export function McpServerFields({
  connectionId,
  errors,
  disabled,
  onConnectionChange,
}: {
  connectionId: string
  errors: Record<string, string>
  disabled?: boolean
  onConnectionChange: (next: string) => void
}) {
  const [servers, setServers] = useState<Connection[]>([])
  const [loadError, setLoadError] = useState<string | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    loadConnections(controller.signal)
      .then((all) => setServers(all.filter((connection) => connection.kind === 'mcp')))
      .catch((error) => {
        if (error instanceof DOMException && error.name === 'AbortError') return
        setLoadError(apiErrorMessage(error))
      })
    return () => controller.abort()
  }, [])

  const error = errors.connection_id ?? loadError

  return (
    <fieldset className="tool-request">
      <legend className="field__label">MCP server</legend>
      <div className="field">
        <label className="field__label" htmlFor="tool-connection">
          Connection
        </label>
        <select
          id="tool-connection"
          className="input"
          value={connectionId}
          onChange={(event) => onConnectionChange(event.target.value)}
          disabled={disabled}
        >
          <option value="">Choose a server…</option>
          {servers.map((server) => (
            <option key={server.id} value={server.id}>
              {server.name} — {server.url}
            </option>
          ))}
        </select>
        <p className="field__hint">
          Add servers and their headers on the <Link to="/studio/connections">Connections</Link>{' '}
          page.
        </p>
        {error && (
          <p className="field__error" role="alert">
            {error}
          </p>
        )}
      </div>
      {connectionId && (
        <McpToolsCheck key={connectionId} connectionId={connectionId} disabled={disabled} />
      )}
    </fieldset>
  )
}
