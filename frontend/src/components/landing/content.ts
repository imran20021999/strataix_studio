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

export const NAV_LINKS = [
  { href: '#how', label: 'How it works' },
  { href: '#features', label: 'Features' },
  { href: '#workspaces', label: 'Workspaces' },
  { href: '#start', label: 'Quick start' },
  { href: '#faq', label: 'FAQ' },
] as const

export const ROLES = [
  { name: 'Owner', can: 'manages members and connections' },
  { name: 'Member', can: 'builds agents and flows' },
  { name: 'Viewer', can: 'reads and runs flows' },
] as const

export const ACCESS_POINTS = [
  'Invite people with a one-time link. Only its hash is stored.',
  'Everything in a workspace is shared, and isolated from every other workspace.',
  'The last owner can never be demoted or removed.',
  'A removed member is signed out at once.',
] as const

export const QUICK_STEPS = [
  {
    title: 'Start it',
    body: 'One command brings up the database, queue, API, worker and web app.',
  },
  {
    title: 'Create your account',
    body: 'The first account owns the workspace. Add a model key on the Connections page.',
  },
  {
    title: 'Build, publish, run',
    body: 'Wire agents and tools on the canvas, publish a version and follow the run live.',
  },
] as const

export const TERMINAL = [
  { prompt: true, text: 'docker compose up -d --build' },
  { prompt: false, text: '✔ db · redis · api · worker · web started' },
  { prompt: true, text: 'open http://localhost:8080' },
  { prompt: false, text: '→ create your account, add a key, build a flow' },
] as const

export const FAQ = [
  {
    q: 'Are my provider keys stored?',
    a: 'Yes, encrypted, under a key that never enters the database. Keys are write-only: the app never shows them again and never logs them.',
  },
  {
    q: 'Which models can I use?',
    a: 'Anthropic, OpenAI, Google Gemini, Mistral and DeepSeek. Add a key for each provider you want on the Connections page.',
  },
  {
    q: 'What happens if a run is interrupted?',
    a: 'Runs are queued and resumed after a crash, and a tool call that already finished is never made again.',
  },
  {
    q: 'Can an agent call any URL?',
    a: 'No. Outbound calls only reach approved public hosts, and private or internal addresses are refused.',
  },
  {
    q: 'Who can change things?',
    a: 'Owners and Members build and edit. Viewers can read everything and run flows.',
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

/** Illustrative hero canvas: positions are percentages of a 560 x 520 board. */
export const CANVAS_NODES = [
  { kind: 'input', title: 'Ticket text', sub: 'starts the run', x: 3, y: 3 },
  { kind: 'agent', title: 'Triage agent', sub: 'model + prompt', x: 28, y: 27 },
  { kind: 'tool', title: 'search_tickets', sub: 'MCP server', x: 53, y: 51 },
  { kind: 'output', title: 'Summary', sub: 'run result', x: 72, y: 75 },
] as const

/** Curves between the nodes in the 560 x 520 board (bottom-centre to top-centre). */
export const CANVAS_LINKS = [
  'M 87 107 C 87 126, 227 121, 227 140',
  'M 227 231 C 227 250, 367 246, 367 265',
  'M 367 356 C 367 375, 473 371, 473 390',
] as const
