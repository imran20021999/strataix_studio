/** All landing-page copy, kept in one place. It describes only what the product does today. */

export const STEPS = [
  {
    index: '01',
    title: 'Build agents',
    body: 'Pick a model from Anthropic, OpenAI, Google Gemini, Mistral or DeepSeek, write the system prompt and attach tools.',
  },
  {
    index: '02',
    title: 'Wire a flow',
    body: 'Lay Input, Agent, MCP tool and Output steps on a canvas in one line, and pass text between them with placeholders.',
  },
  {
    index: '03',
    title: 'Publish and run',
    body: 'Publish an immutable version, run it and follow every step, tool call and token count as it happens.',
  },
] as const

export const CANVAS_STEPS = [
  { name: 'Input', body: 'The text a run starts with.' },
  { name: 'Agent', body: 'Ask a model, with its own prompt and tools.' },
  { name: 'MCP tool', body: 'Call a tool on a remote MCP server.' },
  { name: 'Output', body: 'What the run returns.' },
] as const

export const CAPABILITIES = [
  {
    title: 'Bring your own keys',
    body: 'Model keys and tool headers are stored encrypted and are never shown again.',
  },
  {
    title: 'Remote MCP servers',
    body: 'Connect a server once and use every tool it offers, alongside HTTP and knowledge-base tools.',
  },
  {
    title: 'Live run trace',
    body: 'Steps, tool calls, results and errors stream into the run panel and replay from history.',
  },
  {
    title: 'Versioned publishing',
    body: 'Runs use a published version, so editing the canvas never changes a flow that is running.',
  },
  {
    title: 'Built to recover',
    body: 'Runs queue, resume after a crash and never repeat a completed tool call.',
  },
  {
    title: 'Private workspaces',
    body: 'Each workspace is isolated in the database, and outbound calls only reach approved public hosts.',
  },
] as const

export const PROVIDERS = ['Anthropic', 'OpenAI', 'Google Gemini', 'Mistral', 'DeepSeek'] as const

/** Illustrative run trace shown in the hero. */
export const TRACE = [
  { kind: 'input', label: 'Summarise this support ticket', meta: 'start' },
  { kind: 'agent', label: 'Triage agent', meta: 'streaming' },
  { kind: 'tool', label: 'search_tickets', meta: 'MCP · 240 ms' },
  { kind: 'output', label: 'Summary ready', meta: 'done' },
] as const
