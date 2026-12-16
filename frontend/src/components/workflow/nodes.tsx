import { Handle, type NodeProps, type NodeTypes, Position } from '@xyflow/react'
import type { ReactNode } from 'react'
import { NODE_LABELS, type NodeType } from '../../../shared/graph'
import type { WorkflowNode } from '../../workflow/types'
import { BotIcon, OutputIcon, PlayIcon, ToolIcon } from '../ui/icons'

const STATE_MARK = { done: '✓', failed: '✕', cancelled: '–' } as const

function NodeCard({
  type,
  data,
  selected,
  subtitle,
  icon,
}: {
  type: NodeType
  data: WorkflowNode['data']
  selected?: boolean
  subtitle?: string
  icon: ReactNode
}) {
  const state = data.runState
  return (
    <div
      className={`wf-node wf-node--${type}${selected ? ' is-selected' : ''}${
        state ? ` is-${state}` : ''
      }`}
    >
      <div className="wf-node__head">
        <span className="wf-node__icon" aria-hidden="true">
          {icon}
        </span>
        <span className="wf-node__title">{data.label || NODE_LABELS[type]}</span>
        {state === 'running' && <span className="wf-node__pulse" aria-hidden="true" />}
        {state && state !== 'running' && (
          <span className={`wf-node__state wf-node__state--${state}`} role="img" aria-label={state}>
            {STATE_MARK[state]}
          </span>
        )}
      </div>
      {subtitle && <p className="wf-node__sub">{subtitle}</p>}
    </div>
  )
}

function agentSubtitle(data: WorkflowNode['data']): string {
  if ((data.agentSource ?? 'saved') === 'saved') {
    return data.agentName ?? (data.agentId ? 'Saved agent' : 'Pick an agent')
  }
  return data.model ?? 'Pick a model'
}

function InputNode({ data, selected }: NodeProps<WorkflowNode>) {
  return (
    <>
      <NodeCard
        type="input"
        data={data}
        selected={selected}
        subtitle="The text a run starts with"
        icon={<PlayIcon size={16} />}
      />
      <Handle type="source" position={Position.Right} />
    </>
  )
}

function AgentNode({ data, selected }: NodeProps<WorkflowNode>) {
  return (
    <>
      <Handle type="target" position={Position.Left} />
      <NodeCard
        type="agent"
        data={data}
        selected={selected}
        subtitle={agentSubtitle(data)}
        icon={<BotIcon size={16} />}
      />
      <Handle type="source" position={Position.Right} />
    </>
  )
}

function McpToolNode({ data, selected }: NodeProps<WorkflowNode>) {
  return (
    <>
      <Handle type="target" position={Position.Left} />
      <NodeCard
        type="mcp_tool"
        data={data}
        selected={selected}
        subtitle={data.toolName ?? 'Pick a tool'}
        icon={<ToolIcon size={16} />}
      />
      <Handle type="source" position={Position.Right} />
    </>
  )
}

function OutputNode({ data, selected }: NodeProps<WorkflowNode>) {
  return (
    <>
      <Handle type="target" position={Position.Left} />
      <NodeCard
        type="output"
        data={data}
        selected={selected}
        subtitle="The result of the run"
        icon={<OutputIcon size={16} />}
      />
    </>
  )
}

export const nodeTypes = {
  input: InputNode,
  agent: AgentNode,
  mcp_tool: McpToolNode,
  output: OutputNode,
} as NodeTypes
