import {
  type Graph,
  type GraphNode,
  NODE_LABELS,
  NODE_TYPES,
  type NodeData,
  type NodeType,
} from '../../shared/graph'
import type { WorkflowEdge, WorkflowNode } from './types'

const SAVED_KEYS = [
  'label',
  'note',
  'agentSource',
  'agentId',
  'connectionId',
  'model',
  'systemPrompt',
  'prompt',
  'maxTokens',
  'tools',
  'toolName',
  'arguments',
  'value',
] as const

const ID_BASE: Record<NodeType, string> = {
  input: 'input',
  agent: 'agent',
  mcp_tool: 'tool',
  output: 'output',
}

/** The settings worth saving: display-only fields, empty text and unset values are left out. */
function savedData(data: Record<string, unknown>): NodeData {
  const saved: Record<string, unknown> = {}
  for (const key of SAVED_KEYS) {
    const value = data[key]
    if (value !== undefined && value !== '') saved[key] = value
  }
  return saved as NodeData
}

/** Strips React Flow runtime fields; returns exactly what is persisted. */
export function toPersistedGraph(nodes: WorkflowNode[], edges: WorkflowEdge[]): Graph {
  return {
    nodes: nodes.map((node) => ({
      id: node.id,
      type: node.type as NodeType,
      position: { x: Math.round(node.position.x), y: Math.round(node.position.y) },
      data: savedData(node.data),
    })),
    edges: edges.map((edge) => ({ id: edge.id, source: edge.source, target: edge.target })),
  }
}

type StoredGraph = {
  nodes: { id: string; type: string; position: { x: number; y: number }; data: object }[]
  edges: { id: string; source: string; target: string }[]
}

/**
 * Brings a saved draft up to the four step types. `start` becomes `input`; steps that no longer
 * exist (tool, condition) are dropped with their connections, and their names are returned.
 */
export function upgradeGraph(stored: StoredGraph): { graph: Graph; dropped: string[] } {
  const kept = new Set<string>()
  const dropped: string[] = []
  const nodes: GraphNode[] = []
  for (const node of stored.nodes) {
    const type = node.type === 'start' ? 'input' : node.type
    if (!(NODE_TYPES as readonly string[]).includes(type)) {
      const label = (node.data as { label?: string }).label
      dropped.push(label || node.id)
      continue
    }
    kept.add(node.id)
    nodes.push({
      id: node.id,
      type: type as NodeType,
      position: { ...node.position },
      data: savedData(node.data as Record<string, unknown>),
    })
  }
  const edges = stored.edges
    .filter((edge) => kept.has(edge.source) && kept.has(edge.target))
    .map(({ id, source, target }) => ({ id, source, target }))
  return { graph: { nodes, edges }, dropped }
}

export function fromPersistedGraph(graph: Graph): {
  nodes: WorkflowNode[]
  edges: WorkflowEdge[]
} {
  return {
    nodes: graph.nodes.map((node) => ({
      id: node.id,
      type: node.type,
      position: { ...node.position },
      data: { ...node.data },
    })),
    edges: graph.edges.map((edge) => ({ ...edge, type: 'smoothstep' })),
  }
}

export function serializeGraph(nodes: WorkflowNode[], edges: WorkflowEdge[]): string {
  return JSON.stringify(toPersistedGraph(nodes, edges))
}

/** A readable id the flow's placeholders can use, such as `agent1` in `{{nodes.agent1}}`. */
export function nextNodeId(type: NodeType, taken: Iterable<string>): string {
  const used = new Set(taken)
  const base = ID_BASE[type]
  if ((type === 'input' || type === 'output') && !used.has(base)) return base
  for (let count = 1; ; count += 1) {
    if (!used.has(`${base}${count}`)) return `${base}${count}`
  }
}

/** A new step with sensible starting settings. An output starts by showing the last step. */
export function newNode(
  type: NodeType,
  existing: Pick<WorkflowNode, 'id' | 'type'>[],
  position: { x: number; y: number },
): WorkflowNode {
  const id = nextNodeId(
    type,
    existing.map((node) => node.id),
  )
  return { id, type, position, data: defaultNodeData(type, existing) }
}

export function defaultNodeData(
  type: NodeType,
  existing: Pick<WorkflowNode, 'id' | 'type'>[] = [],
): WorkflowNode['data'] {
  const data: WorkflowNode['data'] = { label: NODE_LABELS[type] }
  if (type === 'agent') {
    data.agentSource = 'saved'
    data.prompt = '{{input}}'
  }
  if (type === 'mcp_tool') data.arguments = {}
  if (type === 'output') {
    const last = [...existing].reverse().find((node) => node.type !== 'output')
    data.value = last && last.type !== 'input' ? `{{nodes.${last.id}}}` : '{{input}}'
  }
  return data
}

/** The nodes in order, from the input to the output, or null unless the edges form one line. */
export function orderedPath(graph: Graph): GraphNode[] | null {
  const byId = new Map(graph.nodes.map((node) => [node.id, node]))
  const inputs = graph.nodes.filter((node) => node.type === 'input')
  if (inputs.length !== 1 || graph.edges.length !== graph.nodes.length - 1) return null

  const following = new Map<string, string>()
  const hasIncoming = new Set<string>()
  for (const edge of graph.edges) {
    if (following.has(edge.source) || hasIncoming.has(edge.target)) return null
    following.set(edge.source, edge.target)
    hasIncoming.add(edge.target)
  }

  const path: GraphNode[] = []
  let current: string | undefined = inputs[0].id
  while (current !== undefined && path.length <= graph.nodes.length) {
    const node = byId.get(current)
    if (!node) return null
    path.push(node)
    current = following.get(current)
  }
  const last = path[path.length - 1]
  return path.length === graph.nodes.length && last.type === 'output' ? path : null
}

/** True when connecting `source` to `target` would close a loop. */
export function wouldLoop(edges: WorkflowEdge[], source: string, target: string): boolean {
  const following = new Map(edges.map((edge) => [edge.source, edge.target]))
  let current: string | undefined = target
  for (let steps = 0; current !== undefined && steps <= edges.length; steps += 1) {
    if (current === source) return true
    current = following.get(current)
  }
  return false
}
