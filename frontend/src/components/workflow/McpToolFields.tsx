import { useState } from 'react'
import type { McpArgument } from '../../api/types'
import {
  argumentText,
  parseArgument,
  parseArgumentsJson,
  withArgument,
} from '../../lib/mcpArguments'
import type { WorkflowNodeData } from '../../workflow/types'
import type { WorkspaceData } from '../../workflow/useWorkspace'
import { useMcpTools } from './useMcpTools'

type Props = {
  data: WorkflowNodeData
  workspace: WorkspaceData
  onChange: (patch: Partial<WorkflowNodeData>) => void
}

function ArgumentBox({
  argument,
  value,
  onChange,
}: {
  argument: McpArgument
  value: unknown
  onChange: (value: unknown) => void
}) {
  const id = `arg-${argument.name}`
  const label = `${argument.name}${argument.required ? ' *' : ''}`
  const multiline = argument.type === 'object' || argument.type === 'array'
  return (
    <div className="field">
      <label className="field__label" htmlFor={id}>
        {label}
      </label>
      {multiline ? (
        <textarea
          id={id}
          className="textarea"
          rows={3}
          value={argumentText(value)}
          onChange={(event) => onChange(parseArgument(argument.type, event.target.value))}
        />
      ) : (
        <input
          id={id}
          value={argumentText(value)}
          placeholder={argument.type === 'string' ? '' : argument.type}
          onChange={(event) => onChange(parseArgument(argument.type, event.target.value))}
        />
      )}
      {argument.description && <p className="field__hint">{argument.description}</p>}
    </div>
  )
}

/** For a server whose tools cannot be listed: the arguments as one JSON object. */
function JsonArguments({
  value,
  onChange,
}: {
  value: Record<string, unknown>
  onChange: Props['onChange']
}) {
  const [text, setText] = useState(Object.keys(value).length > 0 ? JSON.stringify(value) : '')
  const [invalid, setInvalid] = useState(false)

  return (
    <div className={invalid ? 'field field--invalid' : 'field'}>
      <label className="field__label" htmlFor="node-arguments">
        Arguments (JSON)
      </label>
      <textarea
        id="node-arguments"
        className="textarea"
        rows={4}
        value={text}
        onChange={(event) => {
          setText(event.target.value)
          const parsed = parseArgumentsJson(event.target.value)
          setInvalid(!parsed.ok)
          if (parsed.ok) onChange({ arguments: parsed.value })
        }}
      />
      {invalid && <p className="field__error">Enter a JSON object, such as {'{"a": 1}'}.</p>}
    </div>
  )
}

export function McpToolFields({ data, workspace, onChange }: Props) {
  const servers = workspace.connections.filter((item) => item.kind === 'mcp')
  const tools = useMcpTools(data.connectionId)
  const picked =
    tools.status === 'ready' ? tools.tools.find((tool) => tool.name === data.toolName) : undefined
  const current = data.arguments ?? {}

  return (
    <>
      <div className="field">
        <label className="field__label" htmlFor="node-server">
          MCP server
        </label>
        <select
          id="node-server"
          className="input"
          value={data.connectionId ?? ''}
          onChange={(event) =>
            onChange({
              connectionId: event.target.value || undefined,
              toolName: undefined,
              arguments: {},
            })
          }
        >
          <option value="">Choose a server…</option>
          {servers.map((server) => (
            <option value={server.id} key={server.id}>
              {server.name}
            </option>
          ))}
        </select>
        {servers.length === 0 && (
          <p className="field__hint">Add an MCP server on the Connections page first.</p>
        )}
      </div>

      {tools.status === 'loading' && <p className="field__hint">Connecting…</p>}
      {tools.status === 'error' && (
        <p className="field__error" role="alert">
          {tools.message}
        </p>
      )}
      {tools.status === 'ready' && (
        <div className="field">
          <label className="field__label" htmlFor="node-tool-name">
            Tool
          </label>
          <select
            id="node-tool-name"
            className="input"
            value={data.toolName ?? ''}
            onChange={(event) =>
              onChange({ toolName: event.target.value || undefined, arguments: {} })
            }
          >
            <option value="">Choose a tool…</option>
            {tools.tools.map((tool) => (
              <option value={tool.name} key={tool.name}>
                {tool.name}
              </option>
            ))}
          </select>
          {picked?.description && <p className="field__hint">{picked.description}</p>}
        </div>
      )}

      {picked?.arguments.map((argument) => (
        <ArgumentBox
          key={argument.name}
          argument={argument}
          value={current[argument.name]}
          onChange={(value) => onChange({ arguments: withArgument(current, argument.name, value) })}
        />
      ))}
      {picked && (
        <p className="field__hint">
          Text arguments may use placeholders such as {'{{input}}'} or {'{{nodes.agent1}}'}.
        </p>
      )}
      {tools.status === 'error' && <JsonArguments value={current} onChange={onChange} />}
    </>
  )
}
