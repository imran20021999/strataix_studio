import type { Graph, GraphNode, NodeData } from '../../shared/graph'

export const AGENT_ID = '11111111-1111-4111-8111-111111111111'
export const LLM_ID = '22222222-2222-4222-8222-222222222222'
export const MCP_ID = '33333333-3333-4333-8333-333333333333'

export function step(id: string, type: GraphNode['type'], data: NodeData = {}, x = 0): GraphNode {
  return { id, type, position: { x, y: 0 }, data }
}

/** Joins the steps in the order given. */
export function line(...nodes: GraphNode[]): Graph {
  return {
    nodes,
    edges: nodes.slice(1).map((node, index) => ({
      id: `e${index}`,
      source: nodes[index].id,
      target: node.id,
    })),
  }
}

export const savedAgentLine = (): Graph =>
  line(
    step('input', 'input'),
    step('agent1', 'agent', { agentSource: 'saved', agentId: AGENT_ID, prompt: '{{input}}' }),
    step('output', 'output', { value: '{{nodes.agent1}}' }),
  )
