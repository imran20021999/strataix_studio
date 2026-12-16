import { describe, expect, it } from 'vitest'
import type { Agent, Connection } from '../api/types'
import { AGENT_ID, LLM_ID, line, MCP_ID, savedAgentLine, step } from './testGraphs'
import { placeholderProblems, validateFlow, type Workspace } from './validate'

const workspace: Workspace = {
  agents: [{ id: AGENT_ID, name: 'Triage' } as Agent],
  connections: [
    { id: LLM_ID, kind: 'llm', name: 'Key' } as Connection,
    { id: MCP_ID, kind: 'mcp', name: 'Calc' } as Connection,
  ],
}

const messages = (graph: Parameters<typeof validateFlow>[0], space = workspace) =>
  validateFlow(graph, space).map((issue) => issue.message)

describe('validateFlow', () => {
  it('accepts a finished flow', () => {
    expect(messages(savedAgentLine())).toEqual([])
  })

  it('asks for the first steps of an empty canvas', () => {
    expect(messages({ nodes: [], edges: [] })).toEqual([
      'Add an Input and an Output step to begin.',
    ])
  })

  it('wants exactly one input and one output', () => {
    expect(messages(line(step('input', 'input')))).toEqual(['Add an Output step.'])
    expect(
      messages(
        line(step('a', 'input'), step('b', 'input'), step('out', 'output', { value: '{{input}}' })),
      ),
    ).toEqual(['A flow has only one input step.'])
  })

  it('names a step that is not connected to the input', () => {
    const graph = savedAgentLine()
    graph.edges.pop()

    expect(messages(graph)).toEqual(['"Output" is not connected to the Input.'])
  })

  it('checks a saved agent exists', () => {
    const graph = savedAgentLine()
    graph.nodes[1].data.agentId = undefined
    expect(messages(graph)).toEqual(['"Agent" needs an agent.'])

    graph.nodes[1].data.agentId = '99999999-9999-4999-8999-999999999999'
    expect(messages(graph)).toEqual(['"Agent" uses an agent that was deleted.'])
  })

  it('checks an inline agent has a key, a model and real MCP servers', () => {
    const inline = line(
      step('input', 'input'),
      step('ask', 'agent', {
        agentSource: 'inline',
        tools: [{ connectionId: LLM_ID, name: 'x' }],
      }),
      step('output', 'output', { value: '{{nodes.ask}}' }),
    )

    expect(messages(inline)).toEqual([
      '"Agent" needs a model key.',
      '"Agent" needs a model.',
      '"Agent" uses a MCP server that was removed.',
    ])
  })

  it('checks an MCP tool step has a server and a tool', () => {
    const graph = line(
      step('input', 'input'),
      step('tool1', 'mcp_tool', { connectionId: MCP_ID }),
      step('output', 'output', { value: '{{nodes.tool1}}' }),
    )

    expect(messages(graph)).toEqual(['"MCP tool" needs a tool.'])
  })

  it('wants an output value', () => {
    const graph = savedAgentLine()
    graph.nodes[2].data.value = '  '

    expect(messages(graph)).toEqual(['"Output" needs a value to return.'])
  })

  it('catches a placeholder that names a later step or one that does not exist', () => {
    const graph = savedAgentLine()
    graph.nodes[1].data.prompt = 'See {{nodes.output}} and {{nodes.ghost}} and {{oops}}'

    expect(messages(graph)).toEqual([
      '"Agent": {{nodes.output}} is not an earlier step.',
      '"Agent": {{nodes.ghost}} is not an earlier step.',
      '"Agent": {{oops}} is not a placeholder I know.',
    ])
  })
})

describe('placeholderProblems', () => {
  it('looks inside objects and lists, and accepts spaces inside the braces', () => {
    const earlier = new Set(['a'])

    expect(placeholderProblems({ x: ['{{ input }}', { y: '{{nodes.a}}' }] }, earlier)).toEqual([])
    expect(placeholderProblems({ x: [{ y: '{{nodes.b}}' }] }, earlier)).toEqual([
      '{{nodes.b}} is not an earlier step.',
    ])
  })
})
