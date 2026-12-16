# Strataix AI Studio: v1 build specification

The target design, as provided by the project owner. The existing app is being adapted to it one
milestone at a time; see [architecture.md](./architecture.md) for what is built today.

A multi-tenant web app to build, run and monitor agent workflows on a visual canvas.

## 1. Scope

**In v1**

- Sign up, log in, tenant workspace
- Visual canvas with four node types: `input`, `agent`, `mcp_tool`, `output`
- Save drafts and publish immutable versions
- Run a published flow, watch live output, view run history and token usage
- LLM and remote MCP server connections with encrypted keys
- Run recovery, safe retries, durable events, run limits

**Not in v1**

- Custom code nodes, local (stdio) MCP servers
- Branching, loops, parallel paths
- Knowledge base, memory, human approvals, billing, SSO
- Any integration with Strataix Control Plane

## 2. Architecture

```mermaid
flowchart TD
  WEB[Web app: React + React Flow] -->|REST + SSE| API[API: FastAPI]
  API -->|enqueue run| REDIS[(Redis Streams)]
  REDIS --> WORKER[Workers: LangGraph]
  API --> PG[(Postgres)]
  WORKER --> PG
  WORKER --> LLM[LLM APIs]
  WORKER --> MCP[Remote MCP servers]
```

## 3. Tech stack

| Area | Choice |
|---|---|
| Frontend | React, TypeScript, Vite, `@xyflow/react`, Tailwind |
| API | Python 3.12, FastAPI, Pydantic, SQLAlchemy 2, Alembic |
| Engine | `langgraph`, `langchain`, `langchain-mcp-adapters`, `langgraph-checkpoint-postgres` |
| Data | Postgres, Redis |
| Tooling | uv, pytest, ruff, Vitest, Docker Compose |
| Tracing | OpenTelemetry |

Rules:

- Use the LangGraph **library** only. Do not use `langgraph-api` / Agent Server.
- UI design tokens come from `github.com/imran20021999/strataix_design`.

## 4. Repository structure

```text
strataix-studio/
  apps/
    web/                 React app
    api/                 FastAPI routes, auth
    worker/              queue consumer, reaper
  packages/
    core/                DB models, flow schema, settings, crypto
    engine/              flow compiler, node executors, tool ledger
  migrations/            Alembic
  tests/
  docker-compose.yml
  .env.example
```

## 5. Flow format

```json
{
  "schema_version": 1,
  "nodes": [
    { "id": "in", "type": "input", "config": {} },
    { "id": "research", "type": "agent", "config": {
        "llm_connection_id": "uuid",
        "model": "model-name",
        "system_prompt": "You are a research assistant.",
        "prompt": "{{input}}",
        "tools": [{ "connection_id": "uuid", "name": "search" }]
    }},
    { "id": "notify", "type": "mcp_tool", "config": {
        "connection_id": "uuid",
        "tool": "send_message",
        "arguments": { "text": "{{nodes.research}}" }
    }},
    { "id": "out", "type": "output", "config": { "value": "{{nodes.research}}" } }
  ],
  "edges": [["in", "research"], ["research", "notify"], ["notify", "out"]],
  "layout": {}
}
```

Validation: exactly one `input` and one `output`, one linear path, unique IDs, templates reference
earlier nodes only, connections belong to the tenant.

Templates are plain substitution. Never `eval` them.

## 6. Data model

Every table except `tenants` has `tenant_id`.

| Table | Key columns |
|---|---|
| `tenants` | id, name, max_concurrent_runs |
| `users` | id, email, password_hash, role |
| `connections` | id, kind (`llm` or `mcp`), base_url, secret_encrypted |
| `flows` | id, name, draft_json |
| `flow_versions` | id, flow_id, version, spec_json |
| `runs` | id, flow_version_id, status, input, output, lease_owner, lease_expires_at, attempts, tokens_in, tokens_out, error |
| `run_events` | run_id, seq, type, payload, created_at; unique (run_id, seq) |
| `tool_calls` | run_id, node_id, call_id, status, result; unique (run_id, node_id, call_id) |

Enforce isolation with Postgres row-level security. The app role must not bypass it.

## 7. API

| Method | Path | Purpose |
|---|---|---|
| POST | `/auth/signup`, `/auth/login`, `/auth/logout` | httpOnly cookie session |
| GET, POST | `/connections` | Manage keys (never return secrets) |
| GET | `/connections/{id}/tools` | List MCP tools |
| GET, POST | `/flows` | List and create |
| GET, PUT | `/flows/{id}` | Read and save draft |
| POST | `/flows/{id}/publish` | Create a version |
| POST | `/flows/{id}/runs` | Start a run (accepts `Idempotency-Key`) |
| GET | `/runs/{id}` | Status and result |
| GET | `/runs/{id}/events` | SSE, resumes from `Last-Event-ID` |
| POST | `/runs/{id}/cancel` | Cancel |

## 8. Execution and reliability

**Run states:** `queued`, `running`, `succeeded`, `failed`, `cancelled`, `needs_review`.

1. API writes the run to Postgres, then adds its ID to a Redis Stream.
2. A worker claims it with an atomic lease and renews the lease by heartbeat.
3. The worker compiles the flow into a `StateGraph`, with a Postgres checkpointer and
   `thread_id = run_id`. Agent subgraphs share the checkpointer.
4. Each event is saved to `run_events` first, then published to Redis.
5. The worker acknowledges the queue message only after saving the final state.

**Recovery:** a reaper re-queues runs with expired leases and runs stuck in `queued`. Resume from
the last checkpoint. After 3 attempts, mark `failed`.

**Safe retries:** before a tool call, insert into `tool_calls` as `started`.

- Already `succeeded`: return the stored result.
- Still `started` after a crash: the outcome is unknown. Retry only if the tool is marked
  read-only; otherwise set `needs_review`.
- Pass an idempotency key to tools that support one.

**Limits (defaults):** 25 graph steps, 300 seconds, 100,000 tokens per run, 5 concurrent runs per
tenant.

## 9. Security

- Passwords hashed with Argon2; CSRF protection on write requests
- Secrets encrypted with AES-GCM; master key outside the database
- Block private, loopback, link-local and metadata addresses for all user-supplied URLs, including
  after DNS resolution and redirects
- Treat LLM and tool output as untrusted; never render it as raw HTML
- Never log secrets; rate-limit auth and run endpoints

## 10. Configuration

```bash
DATABASE_URL=postgresql+asyncpg://studio:studio@localhost:5432/studio
REDIS_URL=redis://localhost:6379/0
MASTER_ENCRYPTION_KEY=   # 32 random bytes, base64
SESSION_SECRET=
DEFAULT_LLM_BASE_URL=    # optional, any OpenAI-compatible API
OTEL_EXPORTER_OTLP_ENDPOINT=
```

## 11. Build plan

| # | Milestone | Done when |
|---|---|---|
| 1 | Skeleton, Compose, migrations, CI | One command starts everything |
| 2 | Auth, tenants, row-level security | A test proves tenants cannot read each other's data |
| 3 | Connections and encryption | Keys are stored encrypted and never returned |
| 4 | Flow schema, compiler, worker | A JSON flow runs from a test |
| 5 | Queue, leases, reaper, tool ledger, limits | Killing a worker mid-run does not repeat a completed tool call |
| 6 | Events and SSE | Reconnecting replays missed events |
| 7 | Canvas and run screens | A user builds, publishes and runs a flow in the browser |
| 8 | Hardening and deployment | URL blocking tested, backups restored once, 2+ API and worker instances |

## 12. Instructions for the coding agent

- Build one milestone at a time, in order.
- Write tests with each milestone and run them before moving on.
- Check current LangGraph and LangChain docs before using their APIs.
- Ask before adding anything from "Not in v1".
