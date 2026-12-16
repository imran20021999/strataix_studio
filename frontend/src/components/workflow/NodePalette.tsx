import type { ReactElement } from 'react'
import { NODE_LABELS, NODE_TYPES, type NodeType } from '../../../shared/graph'
import { BotIcon, OutputIcon, PlayIcon, ToolIcon } from '../ui/icons'

const NODE_ICONS: Record<NodeType, ReactElement> = {
  input: <PlayIcon size={16} />,
  agent: <BotIcon size={16} />,
  mcp_tool: <ToolIcon size={16} />,
  output: <OutputIcon size={16} />,
}

const NODE_HINTS: Record<NodeType, string> = {
  input: 'Where a run starts',
  agent: 'Ask a model',
  mcp_tool: 'Call an MCP tool',
  output: 'What the run returns',
}

export function NodePalette({ onAdd }: { onAdd: (type: NodeType) => void }) {
  return (
    <aside className="wf-palette" aria-label="Node palette">
      <p className="wf-palette__title">Steps</p>
      <div className="wf-palette__list">
        {NODE_TYPES.map((type) => (
          <button type="button" className="wf-palette__item" key={type} onClick={() => onAdd(type)}>
            <span className={`wf-palette__icon wf-palette__icon--${type}`} aria-hidden="true">
              {NODE_ICONS[type]}
            </span>
            <span className="wf-palette__text">
              <span className="wf-palette__name">{NODE_LABELS[type]}</span>
              <span className="wf-palette__hint">{NODE_HINTS[type]}</span>
            </span>
          </button>
        ))}
      </div>
      <p className="wf-palette__foot">
        Click to add, then connect them in one line from Input to Output.
      </p>
    </aside>
  )
}
