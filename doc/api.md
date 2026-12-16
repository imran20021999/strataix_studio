# API reference

Base path: `/api` (through nginx at http://localhost:8080, or the host API in development).
Interactive docs: **/api/docs** (Swagger UI) and **/api/redoc**; schema at **/api/openapi.json**.

## Authentication

Cookie session:

- `POST /api/auth/signup` or `/api/auth/login` sets `sx_session` (httpOnly, SameSite=Lax,
  30 days, `Secure` when configured).
- Send it back automatically (browser same-origin) or with `Cookie: sx_session=…` (scripts).
- Sessions rotate on login. Logout invalidates the session server-side.

Every endpoint except health and the auth entry points requires a valid session and returns
`401 UNAUTHENTICATED` otherwise.

## Error envelope

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Check the highlighted fields.",
    "fields": { "email": "Enter a valid email" }
  }
}
```

| Code | HTTP | Meaning |
|---|---|---|
| `VALIDATION_ERROR` | 400 | Invalid body/graph; `fields` present |
| `UNAUTHENTICATED` | 401 | Missing/expired session, or bad credentials |
| `FORBIDDEN_ORIGIN` | 403 | Write from an origin other than `APP_ORIGIN` |
| `NOT_FOUND` | 404 | Unknown route/resource, including other users' resources |
| `EMAIL_TAKEN` | 409 | Signup with an existing email |
| `RATE_LIMITED` | 429 | Too many requests (`Retry-After` header) |
| `VERSION_CONFLICT` | 409 | PATCH sent a stale `version`; reload and retry |
| `INVALID_CURSOR` | 400 | Malformed pagination cursor |
| `GRAPH_TOO_LARGE` | 400 | Workflow graph above 256 KB |
| `RUN_TOO_LARGE` | 400 | Run event log above 512 KB |
| `LIVE_RUN_DISABLED` | 503 | The workspace has no key for the agent's provider |
| `NAME_TAKEN` | 409 | A tool or connection with this name (or a second key for a provider) exists |
| `CONNECTION_IN_USE` | 409 | A tool still uses the connection |
| `SECRET_UNREADABLE` | 503 | A saved secret cannot be decrypted with the current master key |
| `MODEL_UNAVAILABLE` | (stream) | The provider does not know this model, or is unreachable |
| `MODEL_AUTH_FAILED` | (stream) | The workspace's key for the provider was rejected |
| `MODEL_ACCESS_DENIED` | (stream) | The key cannot use this model |
| `MODEL_RATE_LIMITED` | (stream) | The provider is busy; retry shortly |
| `MODEL_ERROR` | (stream) | The provider returned an error or rejected the request |
| `INVALID_FLOW` | 400 | The flow document is not valid |
| `NOT_PUBLISHED` | 409 | The flow (or that version) has not been published |
| `IDEMPOTENCY_CONFLICT` | 409 | An `Idempotency-Key` was reused for a different run |
| `TOO_MANY_STREAMS` | 429 | 5 run event streams are already open |
| `INTERNAL_ERROR` | 500 | Unexpected server error |

## Endpoints

| Method | Path | Auth | Request | Success |
|---|---|---|---|---|
| GET | `/api/health` | no | — | `{ok, db}` (503 when DB down) |
| POST | `/api/auth/signup` | no | `{email, password}` | 201 `{user}` + cookie |
| POST | `/api/auth/login` | no | `{email, password}` | 200 `{user}` + cookie |
| POST | `/api/auth/logout` | cookie | — | 204, cookie cleared |
| GET | `/api/auth/me` | yes | — | `{user}` |
| GET | `/api/providers` | yes | — | `{providers}`: each provider's `configured` flag, chat `models`, `defaultModel` and `hostedTools` |
| GET | `/api/agents` | yes | `?limit=&cursor=` | `{agents, nextCursor}` |
| POST | `/api/agents` | yes | agent fields | 201 `{agent}` |
| GET | `/api/agents/{id}` | yes | — | `{agent}` |
| PATCH | `/api/agents/{id}` | yes | partial fields + `version` | `{agent}` |
| DELETE | `/api/agents/{id}` | yes | — | 204 |
| POST | `/api/agents/{id}/run` | yes | `{prompt}` | SSE stream (see below) |
| GET | `/api/workflows` | yes | `?limit=&cursor=` | `{workflows, nextCursor}` |
| POST | `/api/workflows` | yes | `{name, description?}` | 201 `{workflow}` |
| GET | `/api/workflows/{id}` | yes | — | `{workflow}` |
| PATCH | `/api/workflows/{id}` | yes | `{version, name?, description?, graph?}` | `{workflow}` |
| DELETE | `/api/workflows/{id}` | yes | — | 204 |
| POST | `/api/flows/{id}/publish` | yes | `{flow}` | 201 `{version}` |
| GET | `/api/flows/{id}/published` | yes | — | `{version, flow}` (both `null` before the first publish) |
| GET | `/api/flows/{id}/runs` | yes | `?limit=&cursor=` | `{runs, nextCursor}`, newest first, each with `version` |
| POST | `/api/flows/{id}/runs` | yes | `{input, version?}` | 201 `{run}` |
| GET | `/api/runs/{id}` | yes | — | `{run}` |
| GET | `/api/runs/{id}/events` | yes | `Last-Event-ID` header | SSE stream (see Run events) |
| POST | `/api/runs/{id}/cancel` | yes | — | `{run}` |

## Flow runs

The engine's runs, executed by the worker. `{id}` under `/api/flows` is a workflow id. The old
`/api/workflows/{id}/runs` routes (the canvas's simulated runs) are gone.

- **Publish** takes the flow document of [spec.md](./spec.md) section 5 as `flow` and freezes it as
  the next version. The canvas builds it from the draft graph, whose steps are `input`, `agent`,
  `mcp_tool` and `output` with their settings in `data` (`agentSource`, `agentId`, `connectionId`,
  `model`, `systemPrompt`, `prompt`, `maxTokens`, `tools`, `toolName`, `arguments`, `value`); all are
  optional so a half-built draft saves.
- **Published** returns the latest version and its flow document, so the canvas can tell whether it
  has changed since.
- **Run list** is the user's own runs of the flow, newest first, with the version number of each.
- **Start** queues a run of the latest version, or of `version`. `input` is 1 to 20,000 characters.
  With an `Idempotency-Key` header (up to 200 characters), repeating the request returns the same run.
  Without `version`, a repeat after a new publish counts as a different run.
- A **run** has `id`, `flowVersionId`, `status`, `input`, `output`, `error`, `tokensIn`,
  `tokensOut`, `cancelRequested`, `createdAt` and `updatedAt`. To follow it live, use its events.
- `status`: `queued`, `running`, `succeeded`, `failed`, `cancelled`, or `needs_review` (a tool call
  that changes things was cut off, so it may or may not have happened).
- **Cancel** stops a queued run at once and a running one at its next model or tool call.
- **Limits** per run: 25 steps (one model call or one tool call each), 300 seconds of running time,
  100,000 tokens. A workspace runs 5 at once; the rest stay `queued`.
- Starting runs is limited to 20 requests per minute per client.

## Run events

`GET /api/runs/{id}/events` is a Server-Sent Events stream of everything recorded for the run, from
the start, followed live until it is done. Each frame is `id: <number>`, `event: <type>` and
`data: <json>`; numbers start at 1 with no gaps.

| Event | Data |
|---|---|
| `start` | `{attempt}`: a worker took the run |
| `status` | `{status: "queued"}`: a shutdown handed the run back |
| `node:start` | `{nodeId}` |
| `node:end` | `{nodeId, output}` |
| `message` | `{nodeId, text}`: one whole model reply, not word by word |
| `usage` | `{inputTokens, outputTokens}`: totals so far |
| `tool:start` | `{id, nodeId, name, input}` |
| `tool:end` | `{id, nodeId, name, ok, summary}` |
| `done` | `{status, output, error}`: always last |

- **Resume:** send `Last-Event-ID` with the last number received; only later events are sent.
  `EventSource` does this by itself. A finished run with nothing newer answers `204`.
- A connection closes after 5 minutes; reconnect. Lines starting with `:` are keep-alives.
- A user may hold 5 streams open.
- `input`, `output`, `text` and `summary` are cut at 8,000 characters (`input` then becomes a
  string). Treat them as untrusted text.
- After a crash the interrupted step runs again, so after a second `start` a node's `node:start`
  and `message` may repeat. A tool call is announced once; one cut off by the crash has no
  `tool:end` if the run ends `needs_review`.
- What happens inside sub-agents, knowledge search and provider-hosted tools is not listed.

## Connections

A workspace's model keys and MCP servers. Secrets are write-only: no response contains them.

- `GET /api/connections?limit&cursor` — `{ connections, nextCursor }`. Each has `id`, `kind`
  (`llm` or `mcp`), `name`, `provider`, `url`, `secretHint` (last 4 characters of a long key) and
  `headerNames`.
- `POST /api/connections` — `201 { connection }`. A model key: `{ kind: "llm", provider, apiKey,
  name? }`, one per provider. An MCP server: `{ kind: "mcp", name, url, headers? }`; `url` is a
  plain `https` streamable-HTTP endpoint without credentials.
- `PATCH /api/connections/{id}` — `name`, `apiKey`, `url` or `headers`. In `headers`, the value
  `********` keeps what is saved. A new `url` needs the header values typed again.
- `DELETE /api/connections/{id}` — `204`; `409 CONNECTION_IN_USE` while a tool uses it.
- `GET /api/connections/{id}/tools` — connects to a saved MCP server and returns `{ tools: [{ name,
  description }] }` (at most 50). Failures return `400 MCP_CONNECTION_FAILED`.

## Roles, members and invites

Roles: `owner`, `member`, `viewer`. Everyone in a workspace sees the same agents, flows, tools and
runs. Owner and member change them; viewers read and may start and cancel runs. Only owners change
connections, members and invites. A refused call returns `403 FORBIDDEN` ("Your role cannot do that.").
`GET /api/auth/me` and sign-in return `user.role` and `user.workspaceName`.

Owner only:
- `GET /api/members` — `{ members: [{ id, email, role, createdAt }] }`.
- `PATCH /api/members/{id}` — `{ role }`. `409 LAST_OWNER` if it would leave no owner.
- `DELETE /api/members/{id}` — `204`; the person is signed out and what they made moves to you.
  `409 CANNOT_REMOVE_SELF`, `409 LAST_OWNER`.
- `GET /api/invites` — pending invites. `DELETE /api/invites/{id}` — revoke.
- `POST /api/invites` — `{ email, role: "member" | "viewer" }`; `201 { invite }` where `invite.token`
  is shown this once (the link is `/invite/<token>`). Valid 7 days, one use. `409 EMAIL_TAKEN` if the
  email already has an account. A new invite replaces the earlier one for that email.

Public (rate limited like sign-in):
- `GET /api/invite-links/{token}` — `{ invite: { email, role, workspaceName } }`.
- `POST /api/invite-links/{token}/accept` — `{ password }`; creates the account, signs it in,
  `201 { user }`. Unknown, expired, used and revoked links all return the same `404 INVALID_INVITE`.

## Account and workspace

Open to every signed-in role:
- `POST /api/account/password` — `{ currentPassword, newPassword }` (8 to 200 characters, different
  from the current one); `204`. Ends the user's sessions on every other device; this one stays.
  A wrong current password returns `400 WRONG_PASSWORD` (not 401, which would sign the user out
  in the client).
- `POST /api/account/sessions/revoke-others` — `204`; same, without changing the password.
- `GET /api/workspace` — `{ workspace: { name, maxConcurrentRuns, memberCount, limits: { steps,
  seconds, tokens } } }`. The limits are the server's per-run settings.

Owner only:
- `PATCH /api/workspace` — `{ name }` (trimmed, 1 to 120 characters); returns the same shape.

Both account routes share the sign-in rate limit.

## Providers

`GET /api/providers` lists five providers in a fixed order: `anthropic`, `deepseek`, `openai`,
`google`, `mistral`. A provider is `configured` when the workspace has a key for it. For configured
providers the models come from the provider's live model list, filtered to chat models and cached
for about an hour; if discovery fails the static fallback list is returned. Unconfigured providers
return the fallback list, so the editor can still offer them. `hostedTools` lists the built-in tools
the provider runs itself; today only Anthropic, with `["code_interpreter", "web_search"]`. An agent on
any other provider that lists one of them simply runs without it, and the editor shows it as
unavailable.

**Web search during runs.** When an Anthropic agent lists `web_search`, each round offers the
provider's search tool (up to 5 searches per round). Each search streams as a `tool:start` frame
(`input.query`) and a `tool:end` frame (`summary` such as `"5 results"`, or `ok:false` on a failed
search), just like server-run tools.

**Code interpreter during runs.** When an Anthropic agent lists `code_interpreter`, each round offers
the provider's code execution tool: the model runs code in Anthropic's own sandbox (no internet,
billed by the provider), never on this server. Each step streams as `tool:start` (`name`
`"code_interpreter"`, `input.command` or the file operation) and `tool:end` (`summary` such as
`"exit 0, 42 chars output"`; `ok:false` on a non-zero exit or a sandbox error). With both
`web_search` and `code_interpreter` on, search uses the basic `web_search_20250305` version so only
one code sandbox exists.

```json
{"providers":[{"id":"deepseek","label":"DeepSeek","configured":true,
  "models":[{"id":"deepseek-flash","label":"deepseek-flash"}],"defaultModel":"deepseek-flash"}]}
```

An agent carries `provider` and `model`. On create, `provider` is optional and is inferred from the
model id prefix when omitted (for example `deepseek-…` → `deepseek`, `gpt-…`/`o<digit>…` → `openai`).

## Custom tools

Users define their own HTTP tools in the **Tools** library. Each tool is owned by its creator, and
agents can only reference their owner's tools.

- `GET /api/tools?limit&cursor` — paginated list (`{ tools, nextCursor }`), most recently updated first.
- `POST /api/tools` — create (`201 { tool }`). Fields: `name`, `description`, `urlTemplate`, `parameters`,
  `method`, `headers`, `body`.
- `GET /api/tools/{id}` — read one.
- `PATCH /api/tools/{id}` — edit. Send the current `version`; a stale one returns `409 VERSION_CONFLICT`.
- `DELETE /api/tools/{id}` — remove (`204`). Agents that referenced it skip it on their next run.

Rules: `name` is 1–64 letters, digits, `_` or `-`, unique per user, and cannot be a built-in tool
name. `urlTemplate` must be `https://` with a fixed host; `{input_name}` placeholders must match
inputs. Inputs have a type (`string`, `integer`, `number`, `boolean`), an optional description and a
required flag; up to 10 inputs. Placeholder inputs are filled into the path URL-encoded, other inputs
become query parameters, unless an input is used in the body. Each tool has a fixed request:

- `method`: `GET`, `POST`, `PUT`, `PATCH` or `DELETE` (default `GET`).
- `headers`: an object of fixed header names to values, up to 20. Host, Content-Length,
  Transfer-Encoding, Connection and similar hop-by-hop headers are refused. Values are stored
  encrypted and are never sent to the model or returned: responses show each as `********`, and
  sending that back keeps it. Changing the URL's host needs the values typed again.
- `body`: a JSON object sent as `application/json`, up to 8 KB. Only `POST`, `PUT` and `PATCH` send a
  body. A string value that is exactly `{input_name}` is replaced by that input, keeping its type.
  Inputs used in the body are required. An empty object means no body.

Every call goes through the same server allowlist, https-only rule and no-redirect rule as
`http_request`. Writes (`POST`, `PUT`, `PATCH`, `DELETE`) run without a per-call approval, so only
point a tool at hosts you trust to change data.

Agents store a custom tool as `custom:<id>` in their `tools` list. Saving an agent with a reference
to a tool that the user does not own returns `400 VALIDATION_ERROR` on `tools`.

### Tool kinds and knowledge documents

`POST /api/tools` takes `kind`: `http` (default, the fields above), `knowledge`, `agent` or `mcp`. A knowledge tool
needs only `name` and `description`; its URL, inputs, method, headers and body are ignored. A tool's
`kind` cannot change (`400 VALIDATION_ERROR` on `kind`). `kind` is returned on every tool.

An `agent` tool needs `name`, `description` and `agentId` (one of the caller's own agents, else
`400 VALIDATION_ERROR` on `agent_id`); `agentId` can be changed with `PATCH` and is returned on the tool. In a
run the model calls it with `{ "task": "..." }`. The server runs that agent once with its own provider,
model and prompt, with no tools (so agents never chain), at most 2,048 output tokens and an 8,000
character reply. Failures (provider key missing, agent deleted, model error, refusal) come back to the
calling model as an error result, not a failed run.

An `mcp` tool needs `name`, `description` and `connectionId` (one of the workspace's MCP
connections, else `400 VALIDATION_ERROR` on `connection_id`); it can be changed with `PATCH` and is
returned on the tool. The server's host must be in `TOOL_HTTP_ALLOWED_HOSTS` when it is contacted,
and redirects are never followed.

In a run, every tool the server lists becomes a tool named `<tool name>__<server tool>` (characters
outside `A-Za-z0-9_-` become `_`, cut to 64), with the server's input schema. A server that cannot be
reached when the run starts is left out of that run. Results are flattened to text (non-text content
is noted as omitted) and capped at 8,000 characters; server-reported errors become error results.

Documents belong to a knowledge tool (other kinds return `400`) and are scoped to its owner:

- `GET /api/tools/{id}/documents` — `{ documents }` with `status` (`pending`, `ready`, `failed`),
  `error`, `chunkCount`, `source` (`file` or `url`).
- `POST /api/tools/{id}/documents` — multipart `file` (PDF, TXT, Markdown or DOCX, up to 10 MB). `202 { document }`;
  indexing continues in the background.
- `POST /api/tools/{id}/documents/url` — `{ url }`. https only, host on `TOOL_HTTP_ALLOWED_HOSTS`, no
  redirects, page up to 2 MB. `202 { document }`.
- `POST /api/tools/{id}/documents/{docId}/reindex` — rebuild from the stored original (`202`).
- `DELETE /api/tools/{id}/documents/{docId}` — remove it and its passages (`204`).

Up to 200 documents per tool and 2,000 passages per document. Without an OpenAI key in Connections the upload,
URL and re-index endpoints return `503 KNOWLEDGE_DISABLED`. In a run the model calls the tool with
`{ "query": "..." }` and receives the five closest passages, numbered with their document names.

## Tools in live runs

An agent can use server-side tools. Tool ids come from the agent's `tools` list, and the model sees
only each tool's name, description and input schema. Execution stays on the server.

- `http_request`: GET only (the built-in tool). Fetches an `https` URL whose host is in `TOOL_HTTP_ALLOWED_HOSTS`.
  Redirects are not followed, the request times out after 10 s, and the body is capped at 8 KB.
  Hosts outside the allowlist, non-https URLs and URLs with credentials are refused without a request.
  With no allowed hosts configured the tool is not offered to the model.

A run alternates model rounds and tool rounds for at most 5 tool rounds. If the model still asks for
tools after that, the run ends with `error.code = "TOOL_LOOP_LIMIT"`. Tool failures are returned to
the model as error results and do not end the run.

## Live agent runs (SSE)

`POST /api/agents/{id}/run` streams an **ephemeral** live test run. It persists nothing. The
agent's saved `provider`, `model`, `systemPrompt` and `maxTokens` are used; `temperature` is not
sent and `tools` are metadata that is not executed.

Request: `{"prompt": "…"}` (1–20,000 chars). Any provider the workspace has a key for can run live.
Without one the request returns `503 LIVE_RUN_DISABLED`. An
unknown model id surfaces as a provider error inside the stream (`MODEL_UNAVAILABLE`).

The response is `text/event-stream` with one JSON payload per frame:

| Event | Payload | When |
|---|---|---|
| `start` | `{runId, agentId, provider, model, startedAt}` | once, first |
| `delta` | `{text}` | per token chunk |
| `usage` | `{inputTokens, outputTokens}` | once, after generation |
| `done` | `{status, stopReason, finishedAt, error?}` | once, last; `status` is `completed` or `failed` |

`stopReason` is `max_tokens` when the reply was truncated (still completed) and `refusal` when the
model declined (status `failed`, `error.code` `MODEL_REFUSAL`). Failures after the stream opens
arrive in `done`; failures before it use the normal JSON error envelope. Aborting the request
(Stop in the UI) closes the connection and keeps the partial text.

```bash
curl -N -b /tmp/cookies -H 'content-type: application/json' \
  -d '{"prompt":"Say hello in one sentence."}' \
  http://localhost:8080/api/agents/<agent-id>/run
```

## Payload shapes

```jsonc
// User
{ "id": "uuid", "email": "ada@example.com" }

// Agent
{
  "id": "uuid",
  "name": "Triage agent",
  "description": "",
  "model": "claude-sonnet-5-5",
  "systemPrompt": "You are …",
  "temperature": 0.7,
  "maxTokens": 1024,
  "tools": ["web_search", "retrieval"],
  "version": 1,
  "createdAt": "2026-11-27T10:00:00Z",
  "updatedAt": "2026-11-27T10:00:00Z"
}

// Workflow
{
  "id": "uuid",
  "name": "Inbox triage",
  "description": "",
  "graph": {
    "nodes": [
      { "id": "start", "type": "start", "position": {"x": 0, "y": 0}, "data": {} },
      { "id": "agent", "type": "agent", "position": {"x": 240, "y": 0},
        "data": { "agentId": "uuid", "label": "Triage" } },
      { "id": "out", "type": "output", "position": {"x": 480, "y": 0}, "data": {} }
    ],
    "edges": [
      { "id": "e1", "source": "start", "target": "agent" },
      { "id": "e2", "source": "agent", "target": "out" }
    ]
  },
  "nodeCount": 3,
  "version": 1,
  "createdAt": "…",
  "updatedAt": "…"
}

// Run
{
  "id": "uuid",
  "workflowId": "uuid",
  "status": "completed",       // completed | failed | cancelled
  "events": [
    { "type": "run:start", "at": "2026-11-27T10:00:00.000Z", "message": "Run started" },
    { "type": "node:start", "at": "…", "nodeId": "start" },
    { "type": "run:end", "at": "…", "message": "Run completed (mock)." }
  ],
  "startedAt": "…",
  "finishedAt": "…"
}
```

## Pagination

List endpoints accept `limit` (1–100; default 50 for agents/workflows, 20 for runs) and an opaque
`cursor`. Responses include `nextCursor` (`null` on the last page). Cursors are stable under
inserts because they encode `(timestamp, id)`.

```bash
curl -s -b /tmp/cookies "http://localhost:8080/api/agents?limit=20"
# {"agents":[...],"nextCursor":"eyJ0Ijoi..."}
curl -s -b /tmp/cookies "http://localhost:8080/api/agents?limit=20&cursor=eyJ0Ijoi..."
```

## Concurrency

`Agent` and `Workflow` carry an integer `version`. Every `PATCH` must send the version it read;
a stale version returns `409 VERSION_CONFLICT`. The response contains the new version, which the
client must use for its next update. Reads never require a version.

## Validation limits

- Email ≤254, valid format (lower-cased); password 8–200.
- Agent name 1–120 (trimmed), description ≤2000, systemPrompt ≤20 000.
- temperature 0–2 (float), maxTokens 1–32 000, tools from the fixed list.
- Graph: ≤200 nodes, ≤400 edges; node id ≤100, edge id ≤120; edges must reference existing
  nodes; no self-loops; node note ≤2000; serialized graph ≤256 KB.
- Run events: 1–5000; `at`/`startedAt`/`finishedAt` ISO-8601; `finishedAt ≥ startedAt`;
  serialized events ≤512 KB.
- Unknown fields are ignored. `PATCH` bodies need at least one mutable field, must include
  `version` (≥1), and reject explicit nulls.
- Pagination: `limit` 1–100 (default 50; runs default 20); cursors are opaque and validated.

## curl examples

```bash
# signup and keep the cookie
curl -s -c /tmp/cookies \
  -H 'content-type: application/json' \
  -d '{"email":"ada@example.com","password":"correct-horse-battery"}' \
  http://localhost:8080/api/auth/signup

# create an agent
curl -s -b /tmp/cookies \
  -H 'content-type: application/json' \
  -d '{"name":"Triage","model":"claude-sonnet-5-5"}' \
  http://localhost:8080/api/agents

# health (no auth)
curl -s http://localhost:8080/api/health
```

Scripts that send `Origin` must match `APP_ORIGIN` exactly; omit it for non-browser clients.
