# Architecture

## System overview

```
Browser ──► nginx :8080 ──┬── /            → static SPA build (dist/)
                          └── /api/*       → FastAPI (uvicorn) :3001 ──► PostgreSQL 17 :5432
```

- **web** (`rand_app_web`): nginx serves the compiled React app and reverse-proxies `/api`.
  Same origin means session cookies need no CORS and no `Secure`-over-HTTP workarounds beyond
  the explicit `COOKIE_SECURE` setting.
- **api** (2 replicas, `rand_app-api-1/2`): FastAPI application. Not published to the host; only nginx reaches it.
- **db** (`rand_app_db`): Postgres 17, published on 5432 for host tooling and tests.

## Frontend

React 19 + TypeScript, built with Vite 8, plain CSS on Strataix design tokens.

| Concern | Location |
|---|---|
| Routes and lazy loading | `frontend/src/router.tsx` |
| Auth context and guards | `frontend/src/auth/` |
| Typed API client | `frontend/src/api/client.ts` |
| Pages (auth + studio) | `frontend/src/pages/` |
| Workflow canvas | `frontend/src/components/workflow/` |
| Graph validation and mock executor | `frontend/src/workflow/` |
| Design tokens | `frontend/src/styles/tokens.css` |

Routes:

| Path | Guard | Page |
|---|---|---|
| `/` | — | landing page when signed out; redirect to the studio when signed in |
| `/login`, `/signup` | public only | auth pages |
| `/studio` | signed in | overview |
| `/studio/agents` | signed in | agent library |
| `/studio/agents/:id` | signed in | agent editor |
| `/studio/workflows` | signed in | workflow list |
| `/studio/workflows/:id` | signed in | canvas editor (lazy-loaded) |

Key behaviours:
- `AuthProvider` calls `GET /api/auth/me` once on boot; `loading` prevents a login flash.
- A protected 401 anywhere triggers the client's session listener, which clears the user and
  lets the route guard redirect to `/login?next=…`; login/signup/me 401s are excluded.
- Protected routes redirect to `/login?next=…`; the return path is sanitised against open redirects.
- The canvas persists only serialisable node/edge fields; run state is runtime-only.
- **Agent test runs are live**: the editor streams a real model reply from any configured provider
  via `POST /api/agents/{id}/run` (SSE). **Workflow runs are live too**: the canvas
  publishes a flow (`POST /api/flows/{id}/publish`), starts a run and follows it over
  `GET /api/runs/{id}/events` with `api.watch()` (an `EventSource`, which resumes by itself with
  `Last-Event-ID`). `workflow/runView.ts` turns events into what the run panel shows; model and tool
  text is rendered as plain text only.
- **The canvas draws four steps in one line**: Input, Agent, MCP tool and Output
  (`frontend/shared/graph.ts`). The draft keeps each step's settings in the React Flow graph
  (`workflows.graph`); `workflow/flowDocument.ts` turns it into the flow document at publish time,
  and `workflow/validate.ts` mirrors the server's checks so problems are shown before publishing.
  An old draft with `start`, `tool` or `condition` steps is upgraded on load (`start` becomes
  `input`; the others are dropped, and the editor says so).

## Backend

Python 3.13 + FastAPI, Pydantic v2 validation, sync SQLAlchemy 2 + psycopg 3, Alembic migrations.

Request pipeline:

```
security headers → origin check (writes) → rate limit → route → auth dependency → SQLAlchemy
```

| Layer | Location |
|---|---|
| App factory, middleware, error handlers | `backend/app/main.py` |
| Configuration | `backend/app/config.py` |
| Engine and sessions | `backend/app/db.py` |
| ORM models | `backend/app/models.py` |
| Request/response schemas (camelCase aliases) | `backend/app/schemas.py` |
| Password hashing, session tokens, cookies | `backend/app/security.py` |
| Current-user dependency | `backend/app/deps.py` |
| Origin, headers, rate limiting | `backend/app/middleware.py` |
| Routes — HTTP only | `backend/app/routes/` |
| Services — business rules and ownership | `backend/app/services/` |
| Repositories — SQLAlchemy queries only | `backend/app/repositories/` |
| Model provider boundary (Anthropic SDK only here) | `backend/app/llm.py` |
| Flow engine (LangGraph, LangChain) | `backend/app/engine/` |
| Presenters — ORM → DTO | `backend/app/presenters.py` |
| Migrations | `backend/alembic/` |

Design choices:
- **Synchronous SQLAlchemy** with `def` handlers; FastAPI runs them in its thread pool. Simpler
  than async sessions and sufficient at this scale.
- **Services own transactions.** Repositories only `flush`; each mutating use case commits once
  through `services/common.transaction()`, so multi-step operations are atomic or fully rolled back.
- **Pagination everywhere.** Lists take `limit` + opaque `(timestamp, id)` cursors and return
  `nextCursor`; no unbounded queries.
- **Optimistic concurrency.** Agents and workflows carry a `version`; PATCH requires it and a
  stale value returns 409, preventing lost updates from multiple tabs.
- **Enforced boundaries.** `import-linter` contracts keep routes → services → repositories, keep
  services free of FastAPI/Starlette imports, and keep `app.llm` (the only module importing
  `anthropic`) framework-free.
- **Pydantic aliases** (`alias_generator=to_camel`) keep JSON camelCase for the React client.
- **Alembic baseline is idempotent** (`CREATE … IF NOT EXISTS`) so it adopts an existing
  database and still migrates a fresh one. It runs automatically on container boot.
- **Uniform error envelope** `{error:{code,message,fields?}}`; validation errors map from
  FastAPI's 422 to a 400 with per-field messages (login shape errors deliberately return 401).

## Live agent runs

`POST /api/agents/{id}/run` is the only route that calls a model provider:

```
route (SSE framing) → services/live_runs.py (ownership, events)
                    → deps.get_gateway (provider key, cached gateway)
                    → app/llm.py → Anthropic SDK  (transport "anthropic")
                                 → OpenAI SDK    (transport "openai": DeepSeek, OpenAI,
                                                  Gemini, Mistral via base_url)
```

| Provider | Transport | Max-tokens argument | Streams usage |
|---|---|---|---|
| Anthropic | Anthropic SDK | — | native |
| DeepSeek | OpenAI-compatible | `max_tokens` | yes |
| OpenAI | OpenAI-compatible | `max_completion_tokens` | yes |
| Google Gemini | OpenAI-compatible | `max_tokens` | no |
| Mistral | OpenAI-compatible | `max_tokens` | no |

The table lives in `app/providers.py` (pure data, no SDK imports). `app/llm.py` is the only module
that imports a provider SDK. `app/catalog.py` filters discovered ids to chat models and keeps a
TTL cache; discovery runs with a 5 s timeout, no retries, in parallel, and falls back to the
static list on error.

**Knowledge tools.** A tool with `kind=knowledge` owns `knowledge_documents` and
`knowledge_chunks` (pgvector `vector(1536)`, HNSW cosine index). Uploads are stored, queued to an
in-process indexer (`services/knowledge_indexer.py`, 2 workers, own DB sessions) that extracts text
(`app/knowledge/`), chunks it (about 1,000 words, 150 overlap), embeds it (`Embedder` in `app/llm.py`,
OpenAI `text-embedding-3-small`) and marks the document ready or failed. Documents still pending at
startup are marked failed ("Indexing was interrupted"). At run time `services/tool_runtime.py` adds a
search tool per knowledge tool; it embeds the query and reads the nearest chunks with a short session
of its own. The Postgres image is built from `docker/Dockerfile.db` (Alpine plus vendored pgvector).

**Agent tools.** A tool with `kind=agent` stores `config.agentId`. `services/tool_runtime.py` exposes it
as a tool taking a `task`; `services/sub_agent.py` loads the target agent with its own short session, takes
the gateway for that agent's provider (`deps.get_tool_set` supplies `gateway_for`), and collects one
tool-less reply. No tools means no recursion.

**MCP tools.** A tool with `kind=mcp` stores `config.connectionId`; the URL and encrypted headers
belong to that `mcp` connection.
`app/tools/mcp_client.py` is the only module that uses the `mcp` SDK: `RemoteMcpClient` opens a fresh
streamable-HTTP connection per operation inside `anyio.run` (tools run in worker threads), checks the
allowlist first and never follows redirects. `services/tool_runtime.py` lists each referenced server's
tools when the run starts and wraps them with `app/tools/mcp_tool.py`; `deps.get_mcp_client` supplies
the client and tests replace it with an in-process FastMCP server.
`GET /api/connections/{id}/tools` (`services/connections.py`) backs "Test connection".

**Connections and secrets.** `connections` holds one `llm` row per provider and any number of `mcp`
servers per workspace. `app/crypto.py` seals each secret with AES-256-GCM as
`version | nonce | ciphertext`, with the tenant and row ids as associated data, so a value copied to
another row or workspace does not open. HTTP tool headers are sealed the same way in
`custom_tools.headers_encrypted`. `services/connections.py` alone decrypts model keys:
`live_runs.prepare_live_run` puts them on `LiveRunTarget` (excluded from `repr`) before the request
session closes. Gateways, embedders and model lists are cached by provider and a hash of the key.

**Hosted tools (web search, code interpreter).** `web_search` and `code_interpreter` are the built-ins
that the provider runs itself.
`ProviderSpec.hosted_tools` says which providers can (Anthropic only), and
`live_runs.hosted_tools_for` intersects it with the agent's tools; the result is passed to
`gateway.stream(hosted_tools=...)`. `AnthropicGateway` adds the server tool from `app/llm_hosted.py`
(`web_search_20260209` on models that take it, `web_search_20250305` otherwise, `max_uses` 5),
turns `server_tool_use` / `web_search_tool_result` blocks into `HostedToolStart` / `HostedToolEnd`
events (shown as `tool:start` / `tool:end`), and when a round contains server-tool blocks yields
`ProviderContent` with the raw blocks. The run loop stores them on `AssistantTurn.provider_content`
so the next request replays them unchanged. A `pause_turn` stop (the provider's own search loop hit
its limit) is resumed by sending that content back with no new user message; it counts as a round.
`code_interpreter` adds `code_execution_20260521`; its `server_tool_use` names (`bash_code_execution`,
`text_editor_code_execution`) are reported as `code_interpreter`, and its result blocks are summarised
by exit code and output size. With both tools on, search drops to `web_search_20250305`, because the
dynamic-filtering version runs its own code sandbox.

**Tool loop.** `services/live_runs.run_stream` runs model rounds. When a round ends with tool calls,
the server runs each tool (`app/tools/`, framework-free), appends the assistant turn and the tool
results as neutral turns (`llm.AssistantTurn`, `llm.ToolResultsTurn`), and streams another round.
Adapters convert those turns to Anthropic `tool_use`/`tool_result` blocks or OpenAI `tool_calls`
messages. The loop stops when a round has no tool calls or after `MAX_TOOL_ROUNDS` (5).
`tool:start` and `tool:end` frames report progress to the editor.

- Runs are **ephemeral**: prompt, output and tokens are never stored.
- The route is `def`; Starlette iterates the sync generator in a threadpool, so the blocking SDK
  call never touches the event loop. One active stream holds one worker thread.
- The agent is loaded through a `scope="function"` dependency, so the database session closes
  before streaming — a long generation holds a thread but no pooled connection.
- Failures after the first frame become a `done` event with `status:"failed"` (HTTP stays 200);
  failures before streaming use the normal JSON envelope.
- nginx disables proxy buffering for `/api/`; without it SSE frames arrive in one burst.
- Provider keys stay on the server. A workspace without the key gets `503 LIVE_RUN_DISABLED`,
  and the UI disables Run for that agent's provider.

## Flow engine

Flows are the JSON format of [spec.md](./spec.md) section 5: `input`, `agent`, `mcp_tool` and
`output` nodes on one linear path. It has an HTTP API with a live event stream (see
[api.md](./api.md)) but no screen yet.

```
services/flow_versions.py  validate, check ownership, freeze agent settings → flow_versions
services/flow_runs.py      start, read and cancel runs → runs
services/run_execution.py  claim a run under a lease, open the checkpointer, invoke the graph
services/run_control.py    limits, cancellation and the tool call ledger
services/run_events.py     record events and read them back
run_stream.py              stored events → SSE, woken by Redis notices
services/flow_steps.py     per execution: models, keys, tools and MCP servers for each step
engine/compiler.py         flow → LangGraph StateGraph
```

- An agent step names a saved agent (`agent_id`) or defines `llm_connection_id`, `model`, prompts
  and MCP tools inline. Each is a LangChain `create_agent` subgraph, so every model call and tool
  call is checkpointed. `engine/guard.py` applies the test-run rules (refusals, at most 5 tool
  rounds, resuming a paused turn).
- Models come from `engine/chat_models.py`: `langchain-anthropic`, or `langchain-openai` for the
  other four providers. Extra response fields of those non-OpenAI services are not read.
- Saved agents keep their HTTP, knowledge and sub-agent tools; MCP calls go through
  `engine/mcp_adapter.py`, with the same allowlist, redirect, timeout and size limits as test runs.
  Test runs themselves still use `app/llm.py` and `app/tools/mcp_client.py`.
- `thread_id` is the run id, and each step is saved before the next begins, so a run whose worker
  died continues from the last finished step.
- Graph state holds prompts, replies and tool results, never keys or headers.

## Run queue and recovery

```
API: commit the run → add (tenant, run) to the Redis Stream
worker: read → claim (lease) → run the graph → save the final state → acknowledge
reaper: every 10 s, queue again any run nobody holds
```

- The database is the source of truth; a Redis message is only a wake-up, so a lost or repeated one
  is harmless (`app/queue.py`).
- Claiming is one atomic update, under a per-workspace advisory lock that enforces
  `max_concurrent_runs`. The lease lasts 30 s and is renewed every 10 s; every write names its owner,
  so a worker that lost the lease changes nothing. After 3 attempts a run is `failed`.
- Before each tool call the ledger (`tool_calls`, keyed by run, node and call id) records `started`,
  then the result. After a crash a finished call returns its stored result. A call still `started`
  is made again only if the tool is read-only, otherwise the run ends `needs_review`. Read-only:
  GET tools, knowledge search, sub-agents, and MCP tools whose server sets `readOnlyHint`.
  Non-GET HTTP tools also send an `Idempotency-Key` header.
- What is *not* guaranteed: a model call cut off by a crash is made (and billed) again, and tokens of
  sub-agent and knowledge calls are not counted against the run's limit.
- On shutdown the worker hands a run back at its next model or tool call without using an attempt.
  A call longer than 45 s is cut off and recovered like a crash.

## Run events

The worker commits each event to `run_events`, then publishes an empty notice on Redis
(`studio:run:<id>`). A stream subscribes, reads Postgres after its last number, and waits for a
notice or 5 s. Content never travels through Redis, so a lost notice only delays delivery.

- Numbers come from `runs.last_event_seq`, updated in the same transaction as the insert. The row
  lock makes one run's events commit in order, so a reader cannot skip a late one.
- `tool:start`, `tool:end` and `done` commit together with the ledger entry or run status.
- The stream is asynchronous: a watcher holds no thread and no database connection while waiting.
  The limit of 5 streams per user is counted per API process.

## Data model

| Table | Purpose | Notes |
|---|---|---|
| `connections` | Model keys and MCP servers per workspace | Secret encrypted; RLS |
| `invites` | pending invitations | tenant RLS; only the token's sha256 is stored; `auth_find_invite()` looks one up before the invitee has a workspace |
| `tenants` | workspaces | one per account; `max_concurrent_runs` |
| `users` | accounts | unique lower(email) index; Argon2id password hash; `role` |
| `sessions` | login sessions | sha256(token) stored; 30-day expiry; cascade on user delete |
| `agents` | reusable agent configs | model, prompt, temperature, max tokens, tools (JSONB), `version` |
| `workflows` | canvas documents | graph JSONB, 256 KB cap, owner-scoped, `version` |
| `workflow_runs` | the old simulated run history | no longer written or read by the app; kept so no data is lost |
| `flow_versions` | published flows | spec JSON with frozen agent settings; unique per workflow and number |
| `runs` | engine runs | status, input, output, token totals, error; lease, attempts, step count, idempotency key |
| `run_events` | what happened in each run | unique per run and number; removed with their run |
| `tool_calls` | tool call ledger | unique per run, node and call id; removed with their run |
| `checkpoints`, `checkpoint_blobs`, `checkpoint_writes` | LangGraph state | created by the library in 0009, plus `tenant_id` and RLS; removed with their run |
| `checkpoint_migrations` | library bookkeeping | no tenant data; not granted to the app role |
| `alembic_version` | migration state | managed by Alembic |

Every table except `tenants` has a `tenant_id`. Every agent/workflow/run query is also scoped by
`user_id`. Cross-user access returns **404**, not 403.

## Tenant isolation

- The API and worker connect as `rand_app_app`: no superuser, no `BYPASSRLS`, owns no tables.
  Only Alembic uses the owner (`MIGRATION_DATABASE_URL`).
- Every table has a row-level security policy on `current_setting('app.tenant_id')`. With no
  tenant set, a query sees nothing.
- `app/tenancy.py` sets the tenant at the start of each transaction, locally to that transaction,
  so pooled connections never carry it over. `resolve_user`, signup and login bind it; work
  outside a request (knowledge search, sub-agents, indexing) uses `tenant_sessions`.
- Lookups that happen before a tenant is known (user by email, session by token, session cleanup,
  restart recovery) are `SECURITY DEFINER` functions created by migration 0007. The reaper's
  `stale_runs` (0010) is another; it returns ids only.
- A new table with tenant data needs `tenant_id`, a policy and a grant in its own migration.

## Security model

- Passwords: Argon2id. Hashes from before Argon2 (`scrypt$N$r$p$salt$hash`) still verify and are
  replaced on the next successful login.
- Sessions: 32 random bytes (`secrets.token_urlsafe`); only the SHA-256 hash is stored.
  Cookie `sx_session`: httpOnly, SameSite=Lax, path `/`, 30 days, `Secure` when configured.
- Login rotates sessions and removes expired rows; unknown emails still perform a dummy hash.
- Writes with a foreign `Origin` are rejected; Redis-backed rate limits shared by every instance (failing open) (120/min general, 10/min
  auth, 20/min starting runs).
- The API contract and hash/token formats are compatible with the previous Node implementation,
  so existing accounts and sessions keep working.

## Deployment topology

Docker Compose (`compose.yaml`):
- `db`: postgres:17-alpine, named volume, healthcheck.
- `redis`: redis:7-alpine, named volume, published on 127.0.0.1:6379 for host tests.
- `api`: Python image, waits for a healthy DB, runs `alembic upgrade head`, then uvicorn on 3001.
- `worker`: the API image running `python -m app.worker.main`: 4 queue consumers, the reaper and a
  heartbeat.
- `web`: nginx image (built SPA), published on 8080, proxies `/api` to `api:3001`.

See [deployment.md](./deployment.md) for the hardening checklist.

## Extension points

- Live workflow execution: the flow engine above, once it has screens.
- Tool execution: add server-side tools (web search, code execution) to `app/llm.py` once the
  product needs them; v1 deliberately sends none.
- New node types: extend `frontend/shared/graph.ts`, `frontend/src/components/workflow/nodes.tsx`, graph
  validation, and (if persisted) the server graph schema.
- Agent test runs do not use the queue: the streaming path occupies one API thread per run.
