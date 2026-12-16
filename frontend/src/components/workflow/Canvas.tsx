import {
  Background,
  type Connection,
  Controls,
  type OnConnect,
  type OnEdgesChange,
  type OnNodesChange,
  ReactFlow,
  useReactFlow,
} from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { useEffect } from 'react'
import type { WorkflowEdge, WorkflowNode } from '../../workflow/types'
import { nodeTypes } from './nodes'

const FIT = { padding: 0.3, maxZoom: 1, duration: 200 }

/** Brings every step into view when one is added or removed, but not while one is dragged. */
function FitOnCountChange({ count }: { count: number }) {
  const { fitView } = useReactFlow()
  useEffect(() => {
    if (count > 0) void fitView(FIT)
  }, [count, fitView])
  return null
}

export function WorkflowCanvas({
  nodes,
  edges,
  onNodesChange,
  onEdgesChange,
  onConnect,
  onSelectionChange,
  isValidConnection,
}: {
  nodes: WorkflowNode[]
  edges: WorkflowEdge[]
  onNodesChange: OnNodesChange<WorkflowNode>
  onEdgesChange: OnEdgesChange<WorkflowEdge>
  onConnect: OnConnect
  onSelectionChange: (nodeId: string | null) => void
  isValidConnection: (connection: Connection | WorkflowEdge) => boolean
}) {
  return (
    <div className="workflow-canvas">
      <ReactFlow
        nodes={nodes}
        edges={edges}
        nodeTypes={nodeTypes}
        onNodesChange={onNodesChange}
        onEdgesChange={onEdgesChange}
        onConnect={onConnect}
        onSelectionChange={({ nodes: selected }) => onSelectionChange(selected[0]?.id ?? null)}
        isValidConnection={isValidConnection}
        fitView
        fitViewOptions={FIT}
        minZoom={0.3}
        maxZoom={1.6}
        deleteKeyCode={['Backspace', 'Delete']}
        defaultEdgeOptions={{ type: 'smoothstep' }}
      >
        <Background gap={24} size={1} />
        <Controls showInteractive={false} />
        <FitOnCountChange count={nodes.length} />
      </ReactFlow>

      {nodes.length === 0 && (
        <div className="workflow-canvas__empty">
          <p>Add an Input step from the palette to begin.</p>
        </div>
      )}
    </div>
  )
}
