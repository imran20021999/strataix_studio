export const NODE_TYPES = ['input', 'agent', 'mcp_tool', 'output'] as const

export type NodeType = (typeof NODE_TYPES)[number]

export const NODE_LABELS: Record<NodeType, string> = {
  input: 'Input',
  agent: 'Agent',
  mcp_tool: 'MCP tool',
  output: 'Output',
}

/** One tool of a saved MCP server that an agent step may call. */
export type StepTool = { connectionId: string; name: string }

export type AgentSource = 'saved' | 'inline'

/** A step's settings, as saved in the draft. Every field is optional while a flow is half built. */
export type NodeData = {
  label?: string
  note?: string
  // Agent steps: a saved agent, or a model set up on the step itself.
  agentSource?: AgentSource
  agentId?: string
  // The model key (agent steps) or the MCP server (tool steps).
  connectionId?: string
  model?: string
  systemPrompt?: string
  prompt?: string
  maxTokens?: number
  tools?: StepTool[]
  // MCP tool steps.
  toolName?: string
  arguments?: Record<string, unknown>
  // Output steps.
  value?: string
}

export type GraphNode = {
  id: string
  type: NodeType
  position: { x: number; y: number }
  data: NodeData
}

export type GraphEdge = {
  id: string
  source: string
  target: string
}

export type Graph = {
  nodes: GraphNode[]
  edges: GraphEdge[]
}

export const EMPTY_GRAPH: Graph = { nodes: [], edges: [] }

export function nodeLabel(node: GraphNode): string {
  return node.data.label?.trim() || NODE_LABELS[node.type]
}
