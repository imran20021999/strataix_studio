import { describe, expect, it } from 'vitest'
import {
  defaultNodeData,
  fromPersistedGraph,
  newNode,
  nextNodeId,
  orderedPath,
  toPersistedGraph,
  upgradeGraph,
  wouldLoop,
} from './graph'
import { line, savedAgentLine, step } from './testGraphs'

describe('orderedPath', () => {
  it('returns the steps in order from the input to the output', () => {
    const graph = savedAgentLine()
    graph.nodes.reverse()

    expect(orderedPath(graph)?.map((node) => node.id)).toEqual(['input', 'agent1', 'output'])
  })

  it('refuses a branch, a missing link, a loop and a line that does not end in an output', () => {
    const branch = savedAgentLine()
    branch.nodes.push(step('output2', 'output'))
    branch.edges.push({ id: 'x', source: 'agent1', target: 'output2' })
    const gap = savedAgentLine()
    gap.edges.pop()
    const noOutput = line(step('input', 'input'), step('agent1', 'agent'))
    const twoInputs = line(step('input', 'input'), step('input2', 'input'))

    for (const graph of [branch, gap, noOutput, twoInputs]) {
      expect(orderedPath(graph)).toBeNull()
    }
  })
})

describe('wouldLoop', () => {
  it('detects a connection that closes a loop', () => {
    const edges = [
      { id: 'a', source: 'x', target: 'y' },
      { id: 'b', source: 'y', target: 'z' },
    ]

    expect(wouldLoop(edges, 'z', 'x')).toBe(true)
    expect(wouldLoop(edges, 'x', 'z')).toBe(false)
  })
})

describe('ids and new steps', () => {
  it('gives short readable ids that are not taken', () => {
    expect(nextNodeId('agent', ['agent1'])).toBe('agent2')
    expect(nextNodeId('mcp_tool', [])).toBe('tool1')
    expect(nextNodeId('input', [])).toBe('input')
    expect(nextNodeId('output', ['output'])).toBe('output1')
  })

  it('starts an output on the last real step, or the input when there is none', () => {
    expect(defaultNodeData('output', [{ id: 'input', type: 'input' }]).value).toBe('{{input}}')
    expect(
      defaultNodeData('output', [
        { id: 'input', type: 'input' },
        { id: 'agent1', type: 'agent' },
      ]).value,
    ).toBe('{{nodes.agent1}}')
  })

  it('starts an agent on a saved agent with the input as its prompt', () => {
    const node = newNode('agent', [], { x: 1, y: 2 })

    expect(node.id).toBe('agent1')
    expect(node.data).toMatchObject({ agentSource: 'saved', prompt: '{{input}}' })
  })
})

describe('saving and loading', () => {
  it('keeps the step settings and leaves display-only fields out', () => {
    const { nodes, edges } = fromPersistedGraph(savedAgentLine())
    nodes[1].data.runState = 'running'
    nodes[1].data.agentName = 'Triage'
    nodes[1].data.note = ''

    const saved = toPersistedGraph(nodes, edges)

    expect(saved.nodes[1].data).toEqual({
      agentSource: 'saved',
      agentId: '11111111-1111-4111-8111-111111111111',
      prompt: '{{input}}',
    })
    expect(saved.edges).toHaveLength(2)
  })

  it('rounds positions', () => {
    const { nodes, edges } = fromPersistedGraph(line(step('input', 'input')))
    nodes[0].position = { x: 10.6, y: 3.2 }

    expect(toPersistedGraph(nodes, edges).nodes[0].position).toEqual({ x: 11, y: 3 })
  })
})

describe('upgradeGraph', () => {
  const old = {
    nodes: [
      { id: 'start', type: 'start', position: { x: 0, y: 0 }, data: { label: 'Begin' } },
      { id: 'c', type: 'condition', position: { x: 1, y: 0 }, data: { label: 'Is it urgent?' } },
      { id: 't', type: 'tool', position: { x: 2, y: 0 }, data: { tool: 'web_search' } },
      { id: 'out', type: 'output', position: { x: 3, y: 0 }, data: {} },
    ],
    edges: [
      { id: 'e1', source: 'start', target: 'c' },
      { id: 'e2', source: 'c', target: 't' },
      { id: 'e3', source: 'start', target: 'out' },
    ],
  }

  it('turns start into input and drops steps that no longer exist, with their links', () => {
    const { graph, dropped } = upgradeGraph(old)

    expect(graph.nodes.map((node) => [node.id, node.type])).toEqual([
      ['start', 'input'],
      ['out', 'output'],
    ])
    expect(graph.edges.map((edge) => edge.id)).toEqual(['e3'])
    expect(dropped).toEqual(['Is it urgent?', 't'])
  })

  it('changes nothing in a draft that is already current', () => {
    const current = savedAgentLine()

    expect(upgradeGraph(current)).toEqual({ graph: current, dropped: [] })
  })
})
