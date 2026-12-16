import type { Edge, Node } from '@xyflow/react'
import type { NodeData, NodeType } from '../../shared/graph'

export type RunState = 'running' | 'done' | 'failed' | 'cancelled'

/** What the canvas keeps on a node: its saved settings plus display-only fields. */
export type WorkflowNodeData = NodeData & {
  // Shown on the card; never saved.
  agentName?: string
  runState?: RunState
  [key: string]: unknown
}

export type WorkflowNode = Node<WorkflowNodeData, NodeType>

export type WorkflowEdge = Edge
