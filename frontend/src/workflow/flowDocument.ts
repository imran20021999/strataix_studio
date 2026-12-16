import type { Graph, GraphNode } from '../../shared/graph'
import type { FlowDocument } from '../api/types'
import { orderedPath } from './graph'

type Config = Record<string, unknown>

const DEFAULT_PROMPT = '{{input}}'
const DEFAULT_MAX_TOKENS = 1024

function agentConfig(node: GraphNode): Config {
  const { data } = node
  const prompt = data.prompt?.trim() ? data.prompt : DEFAULT_PROMPT
  if ((data.agentSource ?? 'saved') === 'saved') return { agent_id: data.agentId, prompt }
  return {
    llm_connection_id: data.connectionId,
    model: data.model,
    system_prompt: data.systemPrompt ?? '',
    prompt,
    tools: (data.tools ?? []).map((tool) => ({
      connection_id: tool.connectionId,
      name: tool.name,
    })),
    max_tokens: data.maxTokens ?? DEFAULT_MAX_TOKENS,
  }
}

function configOf(node: GraphNode): Config {
  switch (node.type) {
    case 'agent':
      return agentConfig(node)
    case 'mcp_tool':
      return {
        connection_id: node.data.connectionId,
        tool: node.data.toolName,
        arguments: node.data.arguments ?? {},
      }
    case 'output':
      return { value: node.data.value ?? '' }
    default:
      return {}
  }
}

/** The flow document the engine publishes (`doc/spec.md` §5). Throws unless the graph is one line. */
export function toFlowDocument(graph: Graph): FlowDocument {
  const path = orderedPath(graph)
  if (path === null) throw new Error('The steps do not form one line from Input to Output.')
  const layout: Record<string, { x: number; y: number }> = {}
  for (const node of path) layout[node.id] = node.position
  return {
    schema_version: 1,
    nodes: path.map((node) => ({ id: node.id, type: node.type, config: configOf(node) })),
    edges: path.slice(1).map((node, index) => [path[index].id, node.id]),
    layout: { positions: layout },
  }
}

function canonical(value: unknown): string {
  if (Array.isArray(value)) return `[${value.map(canonical).join(',')}]`
  if (value && typeof value === 'object') {
    const entries = Object.entries(value)
      .filter(([, item]) => item !== undefined)
      .sort(([a], [b]) => (a < b ? -1 : 1))
    return `{${entries.map(([key, item]) => `${JSON.stringify(key)}:${canonical(item)}`).join(',')}}`
  }
  return JSON.stringify(value) ?? 'null'
}

/** Whether the canvas still describes the published flow. Positions do not count. */
export function matchesPublished(graph: Graph, published: FlowDocument | null): boolean {
  if (published === null) return false
  try {
    const draft = toFlowDocument(graph)
    return canonical([draft.nodes, draft.edges]) === canonical([published.nodes, published.edges])
  } catch {
    return false
  }
}
