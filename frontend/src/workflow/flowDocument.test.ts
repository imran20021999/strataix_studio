import { describe, expect, it } from 'vitest'
import { matchesPublished, toFlowDocument } from './flowDocument'
import { AGENT_ID, LLM_ID, line, MCP_ID, savedAgentLine, step } from './testGraphs'

const inlineLine = () =>
  line(
    step('input', 'input'),
    step('ask', 'agent', {
      agentSource: 'inline',
      connectionId: LLM_ID,
      model: 'claude-sonnet-5-5',
      systemPrompt: 'Be brief.',
      prompt: 'Sum: {{input}}',
      tools: [{ connectionId: MCP_ID, name: 'add' }],
    }),
    step('sum', 'mcp_tool', {
      connectionId: MCP_ID,
      toolName: 'add',
      arguments: { a: '{{nodes.ask}}', b: 5 },
    }),
    step('output', 'output', { value: 'Total {{nodes.sum}}' }),
  )

describe('toFlowDocument', () => {
  it('writes a saved agent step with its prompt', () => {
    const document = toFlowDocument(savedAgentLine())

    expect(document.schema_version).toBe(1)
    expect(document.nodes).toEqual([
      { id: 'input', type: 'input', config: {} },
      { id: 'agent1', type: 'agent', config: { agent_id: AGENT_ID, prompt: '{{input}}' } },
      { id: 'output', type: 'output', config: { value: '{{nodes.agent1}}' } },
    ])
    expect(document.edges).toEqual([
      ['input', 'agent1'],
      ['agent1', 'output'],
    ])
  })

  it('writes an inline agent and an MCP tool in the engine format, with the default token limit', () => {
    const { nodes } = toFlowDocument(inlineLine())

    expect(nodes[1].config).toEqual({
      llm_connection_id: LLM_ID,
      model: 'claude-sonnet-5-5',
      system_prompt: 'Be brief.',
      prompt: 'Sum: {{input}}',
      tools: [{ connection_id: MCP_ID, name: 'add' }],
      max_tokens: 1024,
    })
    expect(nodes[2].config).toEqual({
      connection_id: MCP_ID,
      tool: 'add',
      arguments: { a: '{{nodes.ask}}', b: 5 },
    })
  })

  it('uses the input as the prompt when none is written', () => {
    const graph = savedAgentLine()
    graph.nodes[1].data.prompt = ''

    expect(toFlowDocument(graph).nodes[1].config.prompt).toBe('{{input}}')
  })

  it('refuses a graph that is not one line', () => {
    const graph = savedAgentLine()
    graph.edges.pop()

    expect(() => toFlowDocument(graph)).toThrow()
  })
})

describe('matchesPublished', () => {
  it('is false before anything is published', () => {
    expect(matchesPublished(savedAgentLine(), null)).toBe(false)
  })

  it('ignores where steps are placed', () => {
    const published = toFlowDocument(inlineLine())
    const moved = inlineLine()
    moved.nodes[1].position = { x: 400, y: 90 }

    expect(matchesPublished(moved, published)).toBe(true)
  })

  it('notices a changed setting, even a nested argument', () => {
    const published = toFlowDocument(inlineLine())
    const edited = inlineLine()
    edited.nodes[2].data.arguments = { a: '{{nodes.ask}}', b: 6 }

    expect(matchesPublished(edited, published)).toBe(false)
  })

  it('is false for a graph that cannot be published', () => {
    const broken = savedAgentLine()
    broken.edges.pop()

    expect(matchesPublished(broken, toFlowDocument(savedAgentLine()))).toBe(false)
  })
})
