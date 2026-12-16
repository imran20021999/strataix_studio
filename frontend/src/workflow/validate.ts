import { type Graph, type GraphNode, nodeLabel } from '../../shared/graph'
import type { Agent, Connection } from '../api/types'
import { orderedPath } from './graph'

export type GraphIssue = { nodeId?: string; message: string }

/** What the workspace has, so a step can be checked against it. */
export type Workspace = { agents: Agent[]; connections: Connection[] }

const PLACEHOLDER = /\{\{(.*?)\}\}/gs
const REFERENCE = /^\s*(?:input|nodes\.([A-Za-z0-9_-]+))\s*$/

function structureIssues(graph: Graph): GraphIssue[] {
  const issues: GraphIssue[] = []
  for (const type of ['input', 'output'] as const) {
    const count = graph.nodes.filter((node) => node.type === type).length
    if (count === 0)
      issues.push({ message: `Add an ${type === 'input' ? 'Input' : 'Output'} step.` })
    if (count > 1) issues.push({ message: `A flow has only one ${type} step.` })
  }
  if (issues.length > 0 || orderedPath(graph) !== null) return issues

  const input = graph.nodes.find((node) => node.type === 'input')
  const reached = reachable(graph, input?.id)
  const lost = graph.nodes.filter((node) => !reached.has(node.id))
  for (const node of lost) {
    issues.push({ nodeId: node.id, message: `"${nodeLabel(node)}" is not connected to the Input.` })
  }
  if (lost.length === 0) {
    issues.push({ message: 'Steps must form one line from Input to Output, with no branches.' })
  }
  return issues
}

function reachable(graph: Graph, start: string | undefined): Set<string> {
  const seen = new Set<string>()
  const queue = start ? [start] : []
  for (let id = queue.shift(); id !== undefined; id = queue.shift()) {
    if (seen.has(id)) continue
    seen.add(id)
    for (const edge of graph.edges) if (edge.source === id) queue.push(edge.target)
  }
  return seen
}

function connectionIssue(
  node: GraphNode,
  id: string | undefined,
  kind: 'llm' | 'mcp',
  workspace: Workspace,
): GraphIssue | null {
  const noun = kind === 'llm' ? 'model key' : 'MCP server'
  const label = nodeLabel(node)
  if (!id) return { nodeId: node.id, message: `"${label}" needs a ${noun}.` }
  const found = workspace.connections.find((item) => item.id === id && item.kind === kind)
  return found ? null : { nodeId: node.id, message: `"${label}" uses a ${noun} that was removed.` }
}

function agentIssues(node: GraphNode, workspace: Workspace): GraphIssue[] {
  const label = nodeLabel(node)
  const { data } = node
  if ((data.agentSource ?? 'saved') === 'saved') {
    if (!data.agentId) return [{ nodeId: node.id, message: `"${label}" needs an agent.` }]
    const exists = workspace.agents.some((agent) => agent.id === data.agentId)
    return exists
      ? []
      : [{ nodeId: node.id, message: `"${label}" uses an agent that was deleted.` }]
  }
  const issues = [connectionIssue(node, data.connectionId, 'llm', workspace)]
  if (!data.model) issues.push({ nodeId: node.id, message: `"${label}" needs a model.` })
  for (const tool of data.tools ?? []) {
    issues.push(connectionIssue(node, tool.connectionId, 'mcp', workspace))
  }
  return issues.filter((issue) => issue !== null)
}

function configIssues(node: GraphNode, workspace: Workspace): GraphIssue[] {
  const label = nodeLabel(node)
  if (node.type === 'agent') return agentIssues(node, workspace)
  if (node.type === 'mcp_tool') {
    const issues = [connectionIssue(node, node.data.connectionId, 'mcp', workspace)]
    if (!node.data.toolName) issues.push({ nodeId: node.id, message: `"${label}" needs a tool.` })
    return issues.filter((issue) => issue !== null)
  }
  if (node.type === 'output' && !node.data.value?.trim()) {
    return [{ nodeId: node.id, message: `"${label}" needs a value to return.` }]
  }
  return []
}

/** Every `{{...}}` in a value that is not understood, or that names a step that is not earlier. */
export function placeholderProblems(value: unknown, earlier: ReadonlySet<string>): string[] {
  if (typeof value === 'string') {
    const problems: string[] = []
    for (const match of value.matchAll(PLACEHOLDER)) {
      const reference = REFERENCE.exec(match[1])
      if (reference === null) problems.push(`${match[0]} is not a placeholder I know.`)
      else if (reference[1] && !earlier.has(reference[1])) {
        problems.push(`${match[0]} is not an earlier step.`)
      }
    }
    return problems
  }
  if (Array.isArray(value)) return value.flatMap((item) => placeholderProblems(item, earlier))
  if (value && typeof value === 'object') {
    return Object.values(value).flatMap((item) => placeholderProblems(item, earlier))
  }
  return []
}

function templateIssues(path: GraphNode[]): GraphIssue[] {
  const earlier = new Set<string>()
  const issues: GraphIssue[] = []
  for (const node of path) {
    const { prompt, systemPrompt, arguments: args, value } = node.data
    for (const problem of placeholderProblems([prompt, systemPrompt, args, value], earlier)) {
      issues.push({ nodeId: node.id, message: `"${nodeLabel(node)}": ${problem}` })
    }
    earlier.add(node.id)
  }
  return issues
}

/** What stops this graph from being published, in words for the person building it. */
export function validateFlow(graph: Graph, workspace: Workspace): GraphIssue[] {
  if (graph.nodes.length === 0) return [{ message: 'Add an Input and an Output step to begin.' }]
  const structure = structureIssues(graph)
  const config = graph.nodes.flatMap((node) => configIssues(node, workspace))
  const path = orderedPath(graph)
  return [...structure, ...config, ...(path ? templateIssues(path) : [])]
}
