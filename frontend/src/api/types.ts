export type Role = 'owner' | 'member' | 'viewer'

export type User = {
  id: string
  email: string
  role: Role
  workspaceName: string
}

export type Workspace = {
  name: string
  maxConcurrentRuns: number
  memberCount: number
  limits: { steps: number; seconds: number; tokens: number }
}
export type WorkspaceEnvelope = { workspace: Workspace }

export type Member = { id: string; email: string; role: Role; createdAt: string }
export type MemberList = { members: Member[] }

export type InviteRole = 'member' | 'viewer'
export type Invite = {
  id: string
  email: string
  role: InviteRole
  createdAt: string
  expiresAt: string
}
export type InviteList = { invites: Invite[] }
/** Only the creation response carries the token. */
export type InviteCreated = { invite: Invite & { token: string } }
export type InvitePreview = {
  invite: { email: string; role: InviteRole; workspaceName: string }
}

export type ProviderId = 'anthropic' | 'deepseek' | 'openai' | 'google' | 'mistral'

export type ProviderModel = { id: string; label: string }

export type ProviderInfo = {
  id: ProviderId
  label: string
  configured: boolean
  models: ProviderModel[]
  defaultModel: string
  /** Built-in tools the provider runs itself (such as web search). */
  hostedTools?: string[]
}

export type ProviderList = { providers: ProviderInfo[] }

export type Agent = {
  id: string
  name: string
  description: string
  provider: ProviderId
  model: string
  systemPrompt: string
  temperature: number
  maxTokens: number
  tools: string[]
  version: number
  createdAt: string
  updatedAt: string
}

export type Workflow = {
  id: string
  name: string
  description: string
  graph: import('../../shared/graph').Graph
  nodeCount: number
  version: number
  createdAt: string
  updatedAt: string
}

export type FlowRunStatus =
  | 'queued'
  | 'running'
  | 'succeeded'
  | 'failed'
  | 'cancelled'
  | 'needs_review'

/** A run of a published flow on the engine. */
export type FlowRun = {
  id: string
  flowVersionId: string
  status: FlowRunStatus
  input: string
  output: string | null
  error: string | null
  tokensIn: number
  tokensOut: number
  cancelRequested: boolean
  createdAt: string
  updatedAt: string
}

/** A run in a flow's history, with the number of the version it ran. */
export type FlowRunItem = FlowRun & { version: number }

export type FlowVersion = { id: string; version: number; createdAt: string }

/** The latest published version and its flow document; both null before the first publish. */
export type PublishedFlow = { version: FlowVersion | null; flow: FlowDocument | null }

export type FlowDocument = {
  schema_version: 1
  nodes: { id: string; type: string; config: Record<string, unknown> }[]
  edges: [string, string][]
  layout: Record<string, unknown>
}

export type AgentPage = { agents: Agent[]; nextCursor: string | null }
export type WorkflowPage = { workflows: Workflow[]; nextCursor: string | null }
export type FlowRunPage = { runs: FlowRunItem[]; nextCursor: string | null }

// Ephemeral agent test-run events (SSE).
export type AgentRunStart = {
  runId: string
  agentId: string
  provider: ProviderId
  model: string
  startedAt: string
}

export type AgentRunUsage = {
  inputTokens: number
  outputTokens: number
}

export type AgentToolStart = {
  id: string
  name: string
  input: Record<string, unknown>
}

export type AgentToolEnd = {
  id: string
  name: string
  ok: boolean
  summary: string
}

// User-defined HTTP tools (Tools library).
export type ToolParamType = 'string' | 'integer' | 'number' | 'boolean'

export type ToolParam = {
  name: string
  type: ToolParamType
  description: string
  required: boolean
}

export type ToolMethod = 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE'

export type ToolKind = 'http' | 'knowledge' | 'agent' | 'mcp'

export type CustomTool = {
  id: string
  kind: ToolKind
  agentId?: string | null
  connectionId?: string | null
  name: string
  description: string
  urlTemplate: string
  parameters: ToolParam[]
  method: ToolMethod
  headers: Record<string, string>
  body: Record<string, unknown>
  version: number
  createdAt: string
  updatedAt: string
}

export type ConnectionKind = 'llm' | 'mcp'

/** A saved model key or MCP server. Secrets are write-only, so none is ever included. */
export type Connection = {
  id: string
  kind: ConnectionKind
  name: string
  provider: ProviderId | null
  url: string
  /** Last characters of a model key, to tell keys apart. */
  secretHint: string
  headerNames: string[]
  createdAt: string
  updatedAt: string
}

export type ConnectionPage = { connections: Connection[]; nextCursor: string | null }

export type McpArgument = { name: string; type: string; required: boolean; description: string }

export type McpToolInfo = { name: string; description: string; arguments: McpArgument[] }

export type DocumentStatus = 'pending' | 'ready' | 'failed'

export type KnowledgeDocument = {
  id: string
  source: 'file' | 'url'
  name: string
  mime: string
  sizeBytes: number
  status: DocumentStatus
  error: string
  chunkCount: number
  createdAt: string
}

export type CustomToolPage = { tools: CustomTool[]; nextCursor: string | null }

export type AgentRunDone = {
  status: 'completed' | 'failed'
  stopReason: string | null
  finishedAt: string
  error?: { code: string; message: string }
}
