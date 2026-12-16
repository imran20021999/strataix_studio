# rand_app

Project instructions for Claude Code. Claude reads this file at the start of every session.

## Overview
Strataix AI Studio: a signed-in user creates **agents** (model + system prompt + tools) and
**workflows** (visual node canvas). Agent **test runs execute live against a chosen provider** (Anthropic,
DeepSeek, OpenAI, Google Gemini or Mistral) and stream into the editor. **Workflows are built on a canvas of four steps in one line** (Input, Agent, MCP tool, Output), published as immutable versions and run by the flow
engine (`backend/app/engine/`) in the worker; the run panel follows each run live over its event stream. The built-in **web search** and **code interpreter** run provider-hosted (Anthropic only). Tools come in kinds: HTTP, **MCP server** (every tool a remote MCP server offers), **agent** (calls another of the user's agents) and **knowledge base** (documents embedded with OpenAI into pgvector
and searched during live runs).

## Build specification
`doc/spec.md` is the v1 target. The existing app is being **adapted** to it, one milestone at a
time (1 skeleton, 2 tenants, 3 connections, 4 flow engine, 5 run queue, 6 run events 7 canvas and run screens, 8 hardening and deployment, 9 the public landing page, 10 roles and invites and 11 account and workspace settings are built). The spec's `flows` table is
the existing `workflows` table. Deliberate differences: `backend/`/`frontend/` layout,
plain CSS, pip, Python 3.13, and the agent features the spec does not mention are kept.

## Tech stack
- Frontend: React 19 + TypeScript, Vite 8, React Router 7, React Flow 13 (`@xyflow/react`)
- API: **Python 3.13 + FastAPI**, Pydantic v2, **SQLAlchemy 2.0 (sync) + psycopg 3**,
  **Alembic** migrations, uvicorn
- Models: official **`anthropic` Python SDK**, isolated in `backend/app/llm.py`; streams over SSE
- Flow engine: **LangGraph** with its Postgres checkpointer; LangChain for models and MCP
  (`langchain-anthropic`, `langchain-openai`, `langchain-mcp-adapters`), used by flows only
- Database: PostgreSQL 17 in Docker Compose, with row-level security per tenant
- Worker: a second process from the API image; takes flow runs from a Redis Stream (`app/queue.py`),
  runs them under a lease and re-queues abandoned ones (`app/worker/`)
- Runtime: everything runs in Docker — nginx serves the built SPA and proxies `/api`, the
  FastAPI container runs the API, Postgres stores data. Runtime is **Docker Desktop**
  (context `desktop-linux`).
- Tests: Vitest + Testing Library (web), pytest + FastAPI TestClient against a real
  Postgres test database (API)
- Styling: plain CSS built on Strataix tokens (`frontend/src/styles/tokens.css`)

## Run everything (Docker)
1. Make sure **Docker Desktop** is running.
2. `docker compose up -d --build`
3. Open **http://localhost:8080** (use `localhost`, not `127.0.0.1` — the API checks Origin).
4. Stop with `docker compose down` (add `-v` only to wipe the database volume).

Services: `web` (nginx, :8080), `api` (FastAPI/uvicorn, internal :3001, not published), `worker`,
`redis` (:6379, this machine only, for tests), `db` (Postgres, :5432 for host tooling). The API runs `alembic upgrade head` on boot and waits for a
healthy DB. Swagger UI lives at `/api/docs` (disable with `ENABLE_DOCS=false`).

**Docker CLI caveat:** the default CLI config references `docker-credential-desktop`, which is not
on PATH, so builds that resolve base images can fail. Public images need no credentials — the
deploy script talks to the Desktop socket with an isolated config:
```
DOCKER_HOST=unix://$HOME/.docker/run/docker.sock DOCKER_CONFIG=$HOME/.docker-anon \
  docker-compose up -d --build
```
`npm run deploy` already does this. For a permanent fix, remove the `credsStore` entry from
`~/.docker/config.json` or put `docker-credential-desktop` on PATH.

## Host development (optional)
Frontend has HMR via Vite; the API can also run on the host against the Docker Postgres.
```
# one-time Python env
/opt/homebrew/bin/python3.13 -m venv .venv
.venv/bin/pip install -r backend/requirements-dev.txt

# terminal 1 — API (uses the Docker Postgres on :5432)
npm run dev:api

# terminal 2 — web
npm run dev            # http://localhost:5173, proxies /api to :3001
```
For host API work, apply migrations with:
```
MIGRATION_DATABASE_URL=postgres://rand_app:rand_app@localhost:5432/rand_app \
  .venv/bin/alembic -c backend/alembic.ini upgrade head
```

## Commands
- Docker: `docker compose up -d --build` · `docker compose down` · `docker compose logs -f`
- Deploy after changes: `npm run deploy` (auto-detects changed service). Force one side with
  `npm run deploy:web` / `npm run deploy:api`; rebuild both with `npm run deploy:all`.
- Install (host tooling/tests): `npm --prefix frontend install`
- Frontend dev: `npm run dev` · API dev: `npm run dev:api`
- Test: `npm test` (web then API). `npm run test:web`, `npm run test:api`
- Typecheck: `npm run typecheck` (web)
- Build (host check): `npm run build`
- Lint/format: `npm run lint` (Biome, Ruff, mypy, import-linter, 600-line check);
  `npm run lint:fix`, `npm run format`
- CI: `.github/workflows/ci.yml` — web lint/types/tests/build, API lint/types/tests, Docker builds
- Database: `npm run db:up`; `npm run db:migrate` (runs Alembic in the API container)

API tests need Postgres and Redis (`docker compose up -d db redis`) and empty Redis database 15.
They create and migrate `rand_app_test` automatically and refuse to touch a database whose
name does not end in `_test`.

## Project structure
- `backend/` — FastAPI app (`app/main.py`), models, schemas, security
- `backend/app/routes/` — thin HTTP handlers (no SQL)
- `backend/app/services/` — business rules and ownership checks
- `backend/app/repositories/` — SQLAlchemy queries only
- `backend/app/presenters.py` — ORM → response DTO mapping
- `backend/app/providers.py` — provider table (ids, transports, keys, fallback models), no SDK imports
- `backend/app/llm.py` — the only module that imports a provider SDK (live run streaming)
- `backend/app/engine/` — flow format, LangGraph compiler and MCP adapter (no database or web
  framework); `chat_models.py` alone imports the LangChain provider packages
- `backend/app/catalog.py` — chat-model filters and the discovery TTL cache (framework-free)
- `backend/alembic/` — Alembic config and the idempotent baseline migration
- `backend/tests/` — pytest suite (auth, agents, workflows, runs, compatibility)
- `docker/` — `Dockerfile.api` (Python), `Dockerfile.web` (nginx), `nginx.conf`
- `compose.yaml` — db + api + web services
- `frontend/src/` — React app (pages, components, auth, workflow engine)
- `frontend/shared/` — frontend constants and graph types (React Flow)
- `scripts/deploy.sh` — change-aware Docker deploy
- `scripts/check-file-size.sh` — 600-line source-file limit (part of `npm run lint`)
- `frontend/public/brand/` — Strataix wordmark and monogram assets
- `frontend/biome.json`, `pyproject.toml` — lint/format/type-check configuration
- `.github/workflows/ci.yml` — CI (web, API, Docker image builds)
- `doc/` — architecture, local-run, deployment, environment-variable, API and testing guides
  (index at `doc/README.md`)
- `journal.md` — chronological change log (see the journaling rule below)

## Backend notes
- Sync SQLAlchemy; route handlers are `def` so FastAPI runs them in its threadpool.
- **Tenants:** the app connects as `rand_app_app`, bound by RLS. Sessions outside a request need
  `tenancy.tenant_sessions`. New tenant tables need `tenant_id`, a policy and a grant.
- **Services own transactions:** repositories only `flush`; one commit per use case via
  `services/common.transaction()`. Never commit inside a repository.
- **List endpoints are paginated:** `limit` + opaque cursor, always return `nextCursor`.
- **Roles and sharing:** a workspace has Owner / Member / Viewer users (`users.role`). Everything in
  it is shared; `user_id` on rows means "created by". Write routes declare `require_builder` (Owner +
  Member) or `require_manager` (Owner only) from `deps.py`; running flows and agent tests is open to
  all roles. A test fails if a write route has neither. Invites (`invites` table) are links: only the
  sha256 of the token is stored, shown once. The last owner cannot be demoted or removed.
- **Optimistic concurrency:** agents/workflows have a `version`; PATCH must send it, stale → 409.
- **Global 401:** the API client notifies AuthProvider; pages don't handle session expiry.
- **Flow runs:** `services/flow_versions.py` publishes a flow (saved agents are copied into the
  version); `services/flow_runs.py` queues runs and `services/run_execution.py` executes them with
  `thread_id = run_id`, so an interrupted run resumes. Every model and tool call goes through
  `services/run_control.py` (limits, cancel, tool call ledger). A new tool kind must set
  `ToolDef.read_only` truthfully: it decides whether a cut-off call is made again. Never put a key or
  header in graph state: it is checkpointed. A newer checkpoint library with more migrations needs a
  new Alembic migration (a test checks).
- **Run events:** commit first, then notify (`services/run_events.py`). A worker's event is written
  with its lease owner, in the same transaction as the change it reports.
- **Outbound URLs:** every tool, MCP and web-page request uses the guarded transports in
  `tools/url_guard.py`: the host must be on the allowlist, and the addresses it resolves to must not
  be private, loopback, link-local, reserved or multicast (the checked address is the one connected
  to). Redirects are never followed. Never build an `httpx` client for user-supplied URLs another way.
- **Several instances:** `compose.yaml` runs 2 `api` and 2 `worker` replicas (no `container_name`);
  the one-shot `migrate` service holds the owner credentials. The rate limiter lives in Redis and
  fails open. nginx re-resolves `api` so replicas are found.
- **Import boundaries:** `import-linter` enforces routes → services → repositories, keeps
  services free of FastAPI/Starlette, and keeps `app.llm` framework-free.
- **Live agent runs:** `POST /api/agents/{id}/run` streams SSE and persists nothing. Any provider
  the workspace has a key for (Connections page) can run live; `GET /api/providers` lists them. Agents may call server-side tools (`http_request`, GET to allowlisted hosts only) in a bounded loop; `TOOL_HTTP_ALLOWED_HOSTS` controls the allowlist. The request never sends
  `temperature` (rejected by current models) or tools. The agent is loaded with a
  `scope="function"` dependency so no DB session is held while streaming.
- API contract is camelCase via Pydantic aliases; errors use
  `{error:{code,message,fields?}}`, matching the React client.
- Passwords are Argon2id. Older `scrypt$N$r$p$salt$hash` hashes still verify and are rehashed on
  login; session token hashes (sha256 hex) are unchanged.
- The Alembic baseline uses `CREATE ... IF NOT EXISTS` so it adopts an existing database.
- The old Node `schema_migrations` table may still exist; it is unused.
- Schema changes require a new Alembic migration; never edit a migration that has shipped.

## Design system
Strataix (https://design.strataix.in). Dark is the default theme via `<html data-theme>`;
light overrides live under `[data-theme='light']`. Never hardcode a color — use `--sx-*` tokens.
Focus ring: 2px accent outline, offset 2. Buttons mirror the site's `.btn-p` / `.btn-s`.

## Security notes
- Session tokens are 32 random bytes (`secrets.token_urlsafe`); only their SHA-256 hash is
  stored. Cookie `sx_session` is httpOnly, SameSite=Lax, `secure` only when configured.
- Every agent/workflow query is scoped by `user_id`, and RLS scopes every table by tenant;
  cross-user access returns 404.
- Mutating requests with a foreign `Origin` are rejected; auth routes are rate limited.
- Passwords use Argon2id; they are never logged or returned.
- Provider keys, MCP headers and HTTP tool headers are per workspace, entered in the app and stored
  encrypted (AES-256-GCM, `app/crypto.py`) under `MASTER_ENCRYPTION_KEY`, which comes from the
  repo-root `.env` (`scripts/init-secrets.sh`) and never enters the database or an image. Secrets
  are write-only: never returned to the frontend, never logged; keep them out of `repr`. Changing
  where a saved header is sent requires typing it again. Prompts and model output are not logged.
  Missing key → `503 LIVE_RUN_DISABLED`.
- nginx disables proxy buffering for `/api/` so SSE frames stream; do not re-enable it.
- Dev defaults are intentionally local: Postgres published with dev credentials,
  `COOKIE_SECURE=false`, public Swagger. Do not reuse these settings for a real deployment.

## Coding standards (mandatory)
Full rules: `doc/coding-standards.md`. The non-negotiables:

- Reuse before writing: shared UI in `frontend/src/components/ui/`, shared helpers in `frontend/src/lib/`,
  `frontend/src/workflow/`, `frontend/shared/`.
- All frontend HTTP goes through `frontend/src/api/client.ts`; **all endpoint paths live in
  `frontend/src/api/endpoints.ts`**. No URL literals in pages/components.
- Backend layering: **routes (HTTP) → services (business rules) → repositories (SQLAlchemy)**.
  Routes contain no DB queries; services contain no FastAPI request/response objects.
- **Max 600 lines per `.ts`/`.tsx`/`.py`/`.css` file** (enforced by
  `scripts/check-file-size.sh` in `npm run lint` and CI). One job per function, ~40–50 lines max.
- Every Python function is annotated; mypy must pass. TypeScript: no `any`, no non-null `!`,
  no `@ts-ignore` without a written reason.
- Brief docstrings/comments for non-obvious code; no commented-out code.
- Add/update tests with every behaviour change.
- **Never commit, push, branch, or open a PR unless the user explicitly asks.**

## Journaling (mandatory)
Every change must be recorded in `journal.md` **before the turn ends** — no exceptions for size.
That includes features, bug fixes, refactors, styling/CSS, configuration, dependencies, docs,
tests, renames, one-line tweaks, and deploys.

- Add a new entry at the **top** of `journal.md` using the format defined in that file.
- Include local date/time, a short title, type, summary, key files, and verification.
- Related edits in one change set may share an entry, but nothing may be left unlogged.
- Record deploys and their result (which image rebuilt, health check outcome).
- Never delete or rewrite past entries; corrections go in a new entry.
- When behavior, setup, or the API changes, update the relevant page under `doc/` as well.

## Conventions
- Keep changes small and focused; don't refactor unrelated code.
- Add or update tests alongside behavior changes; run `npm test` and `npm run typecheck`.
- Keep the API contract in sync with `frontend/src/api/types.ts` (camelCase DTOs, error envelope).
- Run `npm run deploy` after a change set and confirm `/api/health`.
- Never commit secrets (.env, keys, credentials).
- Run `npm run lint` before finishing (Biome for TS/CSS, Ruff + mypy for Python);
  `npm run format` applies formatting.
- CI (`.github/workflows/ci.yml`) runs lint, type checks, both test suites, the web build and
  builds both Docker images.
