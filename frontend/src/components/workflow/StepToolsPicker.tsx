import { useState } from 'react'
import type { StepTool } from '../../../shared/graph'
import type { Connection } from '../../api/types'
import { useMcpTools } from './useMcpTools'

function ServerTools({
  server,
  picked,
  onToggle,
}: {
  server: Connection
  picked: StepTool[]
  onToggle: (tool: StepTool, on: boolean) => void
}) {
  const [open, setOpen] = useState(false)
  const tools = useMcpTools(server.id, open)
  const count = picked.filter((tool) => tool.connectionId === server.id).length

  return (
    <details className="wf-server" onToggle={(event) => setOpen(event.currentTarget.open)}>
      <summary>
        {server.name}
        {count > 0 && <span className="badge badge--blue">{count} chosen</span>}
      </summary>
      {tools.status === 'loading' && <p className="field__hint">Connecting…</p>}
      {tools.status === 'error' && (
        <p className="field__error" role="alert">
          {tools.message}
        </p>
      )}
      {tools.status === 'ready' && tools.tools.length === 0 && (
        <p className="field__hint">This server offers no tools.</p>
      )}
      {tools.status === 'ready' &&
        tools.tools.map((tool) => {
          const chosen = picked.some(
            (item) => item.connectionId === server.id && item.name === tool.name,
          )
          return (
            <label className="wf-check" key={tool.name} title={tool.description}>
              <input
                type="checkbox"
                checked={chosen}
                onChange={(event) =>
                  onToggle({ connectionId: server.id, name: tool.name }, event.target.checked)
                }
              />
              <span>{tool.name}</span>
            </label>
          )
        })}
    </details>
  )
}

/** The MCP tools an agent step may call, picked per saved server. */
export function StepToolsPicker({
  servers,
  picked,
  onChange,
}: {
  servers: Connection[]
  picked: StepTool[]
  onChange: (tools: StepTool[]) => void
}) {
  function toggle(tool: StepTool, on: boolean) {
    const rest = picked.filter(
      (item) => !(item.connectionId === tool.connectionId && item.name === tool.name),
    )
    onChange(on ? [...rest, tool] : rest)
  }

  return (
    <div className="field">
      <span className="field__label">MCP tools</span>
      {servers.length === 0 ? (
        <p className="field__hint">Add an MCP server on the Connections page to offer its tools.</p>
      ) : (
        servers.map((server) => (
          <ServerTools key={server.id} server={server} picked={picked} onToggle={toggle} />
        ))
      )}
    </div>
  )
}
