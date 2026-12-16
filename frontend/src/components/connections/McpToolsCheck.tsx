import { useState } from 'react'
import { api, apiErrorMessage } from '../../api/client'
import { endpoints } from '../../api/endpoints'
import type { McpToolInfo } from '../../api/types'

type Discovery =
  | { status: 'idle' }
  | { status: 'testing' }
  | { status: 'ok'; tools: McpToolInfo[] }
  | { status: 'error'; message: string }

/** Connects to a saved MCP server and lists its tools. Key it by the connection id. */
export function McpToolsCheck({
  connectionId,
  disabled,
}: {
  connectionId: string
  disabled?: boolean
}) {
  const [discovery, setDiscovery] = useState<Discovery>({ status: 'idle' })

  async function handleTest() {
    setDiscovery({ status: 'testing' })
    try {
      const response = await api.get<{ tools: McpToolInfo[] }>(
        endpoints.connections.tools(connectionId),
      )
      setDiscovery({ status: 'ok', tools: response.tools })
    } catch (error) {
      setDiscovery({ status: 'error', message: apiErrorMessage(error) })
    }
  }

  return (
    <div className="mcp-discovery">
      <button
        type="button"
        className="btn-ghost btn--inline"
        onClick={() => void handleTest()}
        disabled={disabled || discovery.status === 'testing'}
      >
        {discovery.status === 'testing' ? 'Connecting…' : 'Test connection'}
      </button>
      {discovery.status === 'error' && (
        <p className="field__error" role="alert">
          {discovery.message}
        </p>
      )}
      {discovery.status === 'ok' && (
        <div className="mcp-discovery__result">
          <p className="field__hint">
            Connected. {discovery.tools.length} tool{discovery.tools.length === 1 ? '' : 's'}{' '}
            available to agents that use this server:
          </p>
          <ul className="mcp-discovery__list">
            {discovery.tools.map((tool) => (
              <li key={tool.name}>
                <code>{tool.name}</code>
                {tool.description && <span> — {tool.description}</span>}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}
