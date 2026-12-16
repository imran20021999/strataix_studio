import { addEdge, type Connection, useEdgesState, useNodesState } from '@xyflow/react'
import { useCallback, useEffect, useMemo, useState } from 'react'
import type { Graph, NodeType } from '../../shared/graph'
import { ApiError, api, apiErrorMessage } from '../api/client'
import { endpoints } from '../api/endpoints'
import type { Workflow } from '../api/types'
import { fromPersistedGraph, newNode, toPersistedGraph, upgradeGraph, wouldLoop } from './graph'
import type { RunState, WorkflowEdge, WorkflowNode, WorkflowNodeData } from './types'

const NODES_PER_ROW = 4
// A draft that had to be changed on load is never equal to what is saved, so it counts as unsaved.
const UPGRADED = 'upgraded'

function snapshot(name: string, graph: Graph): string {
  return JSON.stringify({ name: name.trim(), graph })
}

function randomId(): string {
  return typeof crypto !== 'undefined' && 'randomUUID' in crypto
    ? crypto.randomUUID().slice(0, 8)
    : Math.random().toString(36).slice(2, 10)
}

/** The draft of one workflow: loading, editing, connecting and saving it. */
export function useFlowDraft(id: string) {
  const [name, setName] = useState('Untitled workflow')
  const [nodes, setNodes, onNodesChange] = useNodesState<WorkflowNode>([])
  const [edges, setEdges, onEdgesChange] = useEdgesState<WorkflowEdge>([])
  const [selectedId, setSelectedId] = useState<string | null>(null)

  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [dropped, setDropped] = useState<string[]>([])
  const [baseline, setBaseline] = useState('')
  const [version, setVersion] = useState<number | null>(null)
  const [saving, setSaving] = useState(false)
  const [saveError, setSaveError] = useState<string | null>(null)
  const [conflict, setConflict] = useState(false)

  useEffect(() => {
    const controller = new AbortController()
    setLoading(true)
    setLoadError(null)
    setConflict(false)
    api
      .get<{ workflow: Workflow }>(endpoints.workflows.detail(id), controller.signal)
      .then(({ workflow }) => {
        const upgraded = upgradeGraph(workflow.graph)
        const mapped = fromPersistedGraph(upgraded.graph)
        setNodes(mapped.nodes)
        setEdges(mapped.edges)
        setName(workflow.name)
        setDropped(upgraded.dropped)
        setVersion(workflow.version)
        setBaseline(
          upgraded.dropped.length > 0 ? UPGRADED : snapshot(workflow.name, upgraded.graph),
        )
        setLoading(false)
      })
      .catch((error) => {
        if (error instanceof DOMException && error.name === 'AbortError') return
        setLoadError(apiErrorMessage(error))
        setLoading(false)
      })
    return () => controller.abort()
  }, [id, setNodes, setEdges])

  const graph = useMemo(() => toPersistedGraph(nodes, edges), [nodes, edges])
  const dirty = !loading && baseline !== '' && snapshot(name, graph) !== baseline

  const save = useCallback(async (): Promise<boolean> => {
    if (saving || loading || version === null) return false
    setSaving(true)
    setSaveError(null)
    setConflict(false)
    const trimmed = name.trim() || 'Untitled workflow'
    try {
      const { workflow } = await api.patch<{ workflow: Workflow }>(endpoints.workflows.detail(id), {
        name: trimmed,
        graph,
        version,
      })
      setName(workflow.name)
      setBaseline(snapshot(workflow.name, graph))
      setVersion(workflow.version)
      setDropped([])
      return true
    } catch (error) {
      if (error instanceof ApiError && error.code === 'VERSION_CONFLICT') setConflict(true)
      setSaveError(apiErrorMessage(error))
      return false
    } finally {
      setSaving(false)
    }
  }, [id, name, graph, saving, loading, version])

  function selectNode(nodeId: string | null | undefined) {
    const target = nodeId ?? null
    setSelectedId(target)
    setNodes((current) =>
      current.map((node) =>
        node.selected === (node.id === target) ? node : { ...node, selected: node.id === target },
      ),
    )
  }

  function addNode(type: NodeType) {
    const count = nodes.length
    const position = {
      x: 140 + (count % NODES_PER_ROW) * 240,
      y: 120 + Math.floor(count / NODES_PER_ROW) * 150,
    }
    const node = { ...newNode(type, nodes, position), selected: true }
    setNodes((current) => [...current.map((item) => ({ ...item, selected: false })), node])
    setEdges((current) => current.map((edge) => ({ ...edge, selected: false })))
    setSelectedId(node.id)
  }

  function updateSelected(patch: Partial<WorkflowNodeData>) {
    if (!selectedId) return
    setNodes((current) =>
      current.map((node) =>
        node.id === selectedId ? { ...node, data: { ...node.data, ...patch } } : node,
      ),
    )
  }

  function deleteSelected() {
    if (!selectedId) return
    setNodes((current) => current.filter((node) => node.id !== selectedId))
    setEdges((current) =>
      current.filter((edge) => edge.source !== selectedId && edge.target !== selectedId),
    )
    setSelectedId(null)
  }

  /** Steps form one line: each has at most one way in and one way out, and nothing loops. */
  function isValidConnection(connection: Connection | WorkflowEdge): boolean {
    const { source, target } = connection
    if (!source || !target || source === target) return false
    const from = nodes.find((node) => node.id === source)
    const to = nodes.find((node) => node.id === target)
    if (!from || !to || from.type === 'output' || to.type === 'input') return false
    if (edges.some((edge) => edge.source === source || edge.target === target)) return false
    return !wouldLoop(edges, source, target)
  }

  function connect(connection: Connection) {
    setEdges((current) =>
      addEdge({ ...connection, id: `edge-${randomId()}`, type: 'smoothstep' }, current),
    )
  }

  /** Light up the steps of a run on the canvas. */
  const showRunStates = useCallback(
    (states: Record<string, RunState>) => {
      setNodes((current) => {
        let changed = false
        const next = current.map((node) => {
          const state = states[node.id]
          if (node.data.runState === state) return node
          changed = true
          return { ...node, data: { ...node.data, runState: state } }
        })
        return changed ? next : current
      })
    },
    [setNodes],
  )

  /** Show saved agents' names on their steps. */
  const showAgentNames = useCallback(
    (names: Record<string, string>) => {
      setNodes((current) => {
        let changed = false
        const next = current.map((node) => {
          const wanted = node.data.agentId ? names[node.data.agentId] : undefined
          if (node.type !== 'agent' || node.data.agentName === wanted) return node
          changed = true
          return { ...node, data: { ...node.data, agentName: wanted } }
        })
        return changed ? next : current
      })
    },
    [setNodes],
  )

  return {
    name,
    setName,
    nodes,
    edges,
    graph,
    onNodesChange,
    onEdgesChange,
    selectedId,
    selectedNode: nodes.find((node) => node.id === selectedId),
    selectNode,
    setSelectedId,
    addNode,
    updateSelected,
    deleteSelected,
    isValidConnection,
    connect,
    showRunStates,
    showAgentNames,
    loading,
    loadError,
    dropped,
    dirty,
    saving,
    saveError,
    conflict,
    save,
  }
}
