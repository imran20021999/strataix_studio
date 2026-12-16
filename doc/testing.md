# Testing

## Suites

| Suite | Tooling | Location | Count (current) |
|---|---|---|---|
| Frontend | Vitest + Testing Library + jsdom | `frontend/src/**/*.test.ts(x)` | 179 tests / 29 files |
| API | pytest + FastAPI TestClient (httpx) + real Postgres | `backend/tests/` | 430 tests |

Commands:

```bash
npm test           # web, then API
npm run test:web
npm run test:api
npm run typecheck
npm run build
```

Requirements: Postgres and Redis reachable (Docker `db` on localhost:5432, `redis` on
localhost:6379) and the Python venv at `.venv`.
Milestone 8 suites: `test_url_guard.py` (address table, transports with fake resolvers, pinning, mixed
answers, rebinding, redirects not followed, each tool path), `test_rate_limit.py` (Redis limiter shared by
two app instances, window reset, fail-open) and a two-worker case in `test_worker_recovery.py`.
Milestone 10 suites: `test_permissions.py` (every write route declares a role dependency, permission
table) and `test_members.py` (sharing inside a workspace and not across, role matrix, members, invite
lifecycle, last owner, removal keeps work, token never stored); `invites` is in the RLS test.
Milestone 11 suite: `test_account.py` (password change signs out other devices only, wrong or unchanged
password refused, revoke-others, workspace read by every role, rename owner-only and validated).
Manual checks: `npm run backup && npm run backup:verify`; `docker compose ps` shows 2 `api` and 2
`worker` healthy; stopping one replica leaves `/api/health` answering.

The API tests default to `postgres://rand_app:rand_app@localhost:5432/rand_app` and derive the
test database from it; override with `DATABASE_URL` or `DATABASE_URL_TEST`.

## API test isolation

`backend/tests/conftest.py`:

1. Validates that the test database name ends in `_test` (refuses anything else).
2. Creates `rand_app_test` if missing (connecting to the `postgres` maintenance DB).
3. Runs `alembic upgrade head`.
4. Sets `RATE_LIMIT_ENABLED=false` and `NODE_ENV=test`.
5. Truncates `tenants CASCADE` as the owner before each test. The app under test connects as the
   restricted role `rand_app_app`, so row-level security applies.

Tests use FastAPI's `TestClient`; each client keeps its own cookie jar, which makes multi-user
and ownership tests straightforward.

## What is covered

- **Auth:** signup/normalisation, cookie flags, duplicate email, short password, malformed email,
  session rotation, generic 401 parity, `/me`, expiry, logout, CSRF origin rules, login shape
  errors returning 401.
- **Agents:** auth required, defaults, validation, CRUD round-trip, per-user list scoping,
  cross-user 404s, malformed UUID.
- **Workflows:** empty document, save/reload round-trip, dangling edges, duplicate ids, 256 KB
  cap, cross-user 404s.
- **Workflow drafts:** the four step types and their settings round-trip, half-built drafts save, and the old
  `start`/`tool`/`condition` types are refused.
- **Flow reads** (`test_flow_reads.py`): the latest published version and flow, run list order,
  version numbers, pagination, bad cursor, cross-user 404, no session 401. MCP tool discovery lists each
  tool's arguments (`test_mcp_tools.py`).
- **Tenant isolation** (`test_tenant_isolation.py`): the app role cannot bypass RLS; no table lets
  one tenant read or change another's rows; pooled connections keep no tenant.
- **Worker** (`test_worker.py`): heartbeat with a fake Redis.
- **Flow engine** (`test_flow_spec.py`, `test_flow_runs.py`, `test_flow_engine.py`): flow rules and
  templates; JSON flows run against real Postgres with a scripted model and an in-process MCP server;
  resume after a crash; no key or header in a checkpoint; another workspace's agents and connections
  refused; each provider's endpoint and token limit. No test calls a real provider.
- **Runs** (`test_run_control.py`, `test_run_api.py`, `test_worker_recovery.py`): leases, limits,
  cancellation and shutdown; the run API, idempotency and the queue; and, with a real worker
  process killed by SIGKILL, that a completed tool call is not repeated.
- **Run events** (`test_run_events.py`): what a run records, and, against a real server, that
  reconnecting replays exactly the missed events.
- **Compatibility/security:** Argon2 hashes, rehash of older accounts on login, Node-generated scrypt hashes verify, legacy session token hashes
  work, shared error envelope, OpenAPI/Swagger served.
- **Pagination & concurrency:** cursor pages for agents/workflows/runs, invalid cursors, version
  increments, stale PATCH → 409, missing version → 400.
- **Live runs:** auth, ownership 404s, missing provider key → 503 naming the variable, gateway
  selected by the agent's provider, streamed start/delta/usage/done order, mid-stream failure,
  refusal, `max_tokens`, and that the gateway receives the saved agent configuration. A fake
  gateway is injected with `app.dependency_overrides`; tests never call a real provider (every
  provider key is blank in conftest).
- **Provider adapters** (`test_llm_adapters.py`): the OpenAI-compatible adapter against a fake
  client: request shape per provider (`max_completion_tokens` for OpenAI, `stream_options` only
  for DeepSeek/OpenAI), text deltas, usage, finish-reason mapping, and SDK errors → safe codes.
- **Custom tools** (`test_custom_tools.py`): CRUD, version conflicts, name rules, URL template checks,
  ownership, and agent references. **Tools** (`test_live_run_tools.py`, `test_llm_adapters.py`): allowlist and scheme checks, redirects not
  followed, body truncation, timeouts; the tool loop with a scripted gateway (tool round, result
  turns, round limit, unknown tool, refused host, no hosts configured). HTTP goes to a fake
  transport; no test calls a real API.
- **Knowledge tools** (`test_knowledge_ingest.py`, `test_knowledge_api.py`, `test_live_run_knowledge.py`):
  extraction and chunking from in-memory fixtures; upload, indexing, re-index, delete, URL allowlist,
  ownership, restart recovery and the missing-key 503, with a fake keyword embedder and indexing run
  inline; a live run whose search tool ranks real pgvector rows. Frontend: `KnowledgeDocuments.test.tsx`.
- **Agent tools** (`test_agent_tools.py`): create/validate/patch, delegation with the helper's own prompt and
  no tools, and error results for provider failure, deleted target and missing key.
- **Providers & discovery** (`test_providers.py`): auth, configured flags, fallback lists, injected
  discovery, failure fallback, TTL cache, and chat-model filters. Live discovery against real
  providers is not exercised in CI; it is verified manually with real keys.
- **Frontend:** login/signup flows (API mocked), route guards, open-redirect sanitising, graph
  paths, flow validation, the flow document and its comparison with the published one, the run event
  reducer (repeats after a crash), `api.watch` with a fake `EventSource`, the publish and run hooks, the
  inspector and Run panel (including that model output is shown as plain text), global 401 listener, SSE
  frame parsing, streaming client and the agent Run panel.

## Adding tests

- API: add a case to the relevant `backend/tests/test_*.py`; use `helpers.py` for signup/agent/
  workflow/run factories. Assert status **and** body shape. Password hashing is intentionally
  slow — avoid unnecessary signups.
- Frontend: put `.test.ts(x)` next to the unit. Mock `fetch` with a small object
  (`{ok,status,text}`); no network. Wrap router-dependent pages in `MemoryRouter` +
  `AuthProvider initialUser={null}`.
- Cover the failure path, not just the happy path.

## Manual end-to-end checklist

Run after significant changes (all current flows pass):

1. `docker compose up -d --build`, open http://localhost:8080.
2. Sign up a new account → lands on `/studio`; reload stays signed in.
3. Create/edit an agent; reload; data persists.
4. Create a workflow, add Input/Output (and an Agent or MCP tool) steps, connect, save, reload — graph restored.
5. Publish, type an input and Run: steps stream in, nodes turn done, the run appears under "Runs"; reload
   and open it to replay.
6. Cancel a run mid-flight; status shows cancelled.
7. Sign out → `/login`; deep-link `/studio` while signed out redirects to login.
8. Old account login (created before the Python port) still works.
9. `/api/health` → `{"ok":true,"db":true}`.

## Linting and CI

- **Web:** Biome (lint + format) — `npx biome check .`
- **API:** Ruff (lint + format), mypy and import-linter —
  `ruff check api`, `ruff format --check api`, `mypy`, `lint-imports pyproject.toml`
- **One command:** `npm run lint`; apply fixes with `npm run lint:fix` and `npm run format`
- **File size:** `npm run lint:size` enforces the 600-line source-file limit
- **CI:** `.github/workflows/ci.yml` runs web lint/typecheck/tests/build, API lint/typecheck/tests
  against a Postgres service, and builds both Docker images. It does not deploy.
- ESLint is not used because typescript-eslint's current peer range excludes TypeScript 7.

## Gaps

- No browser-level e2e suite checked into the repo; the manual checklist above is used.
- pytest emits a Starlette deprecation warning about httpx/httpx2; harmless for now.
