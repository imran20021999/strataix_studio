# Environment variables

The API reads configuration through Pydantic settings (`backend/app/config.py`). Variable names are
case-insensitive. In Docker, values come from `compose.yaml`; for host development they can come
from a `.env` file at the repository root (gitignored) or the shell.

## API variables

| Variable | Required | Default | Used by | Description |
|---|---|---|---|---|
| `DATABASE_URL` | yes | — | API, worker | Postgres URL for the restricted role `rand_app_app`. `postgres://` and `postgresql://` are normalised to the psycopg driver. |
| `MIGRATION_DATABASE_URL` | no | `DATABASE_URL` | Alembic, pytest | Postgres URL for the database owner. Migrations need it when `DATABASE_URL` is the app role. |
| `APP_DB_PASSWORD` | no | `rand_app_app` | migration 0007, pytest | Password given to the `rand_app_app` role. Must match `DATABASE_URL`. |
| `MASTER_ENCRYPTION_KEY` | yes | — | API, migration 0008 | 32 random bytes, base64. Encrypts saved model keys and tool headers. The API refuses to start without it. |
| `REDIS_URL` | no | `redis://localhost:6379/0` | API, worker | The run queue. |
| `REDIS_URL_TEST` | no | `redis://localhost:6379/15` | pytest | Tests empty this Redis database. |
| `WORKER_CONCURRENCY` | no | `4` | worker | Runs one worker executes at the same time. |
| `RUN_MAX_STEPS` | no | `25` | worker | Model and tool calls per run. |
| `RUN_TIMEOUT_SECONDS` | no | `300` | worker | Running time per run, not counting time queued. |
| `RUN_MAX_TOKENS` | no | `100000` | worker | Input plus output tokens per run. |
| `DATABASE_URL_TEST` | no | derived from the owner URL → `/rand_app_test` | pytest | Test database. Must end in `_test`. |
| `HOST` | no | `127.0.0.1` | uvicorn | Bind address. Compose sets `0.0.0.0` so nginx can reach the API. |
| `PORT` | no | `3001` | uvicorn | API port inside the container. |
| `APP_ORIGIN` | no | `http://localhost:5173` | CSRF origin check | Exact browser origin allowed to make writes. Compose sets `http://localhost:8080`. |
| `NODE_ENV` | no | `development` | secure-cookie default | `development` \| `test` \| `production`. Compose sets `production`. |
| `COOKIE_SECURE` | no | derived: true when `NODE_ENV=production` | session cookie | Override the `Secure` flag. Compose sets `false` for local HTTP. Set `true` behind HTTPS. |
| `RATE_LIMIT_ENABLED` | no | `true` | middleware | Set `false` in tests; keep `true` in production. |
| `ENABLE_DOCS` | no | `true` | Swagger/ReDoc/OpenAPI | `false` hides `/api/docs`, `/api/redoc`, `/api/openapi.json`. |
| `LANGGRAPH_STRICT_MSGPACK` | no | `false` | worker | Compose sets `true`: checkpoints may only be read back as known types. |
| `LANGSMITH_TRACING` | no | off | worker | Keep off. `true` would send prompts and model output to LangChain's tracing service. |
| `TOOL_HTTP_ALLOWED_HOSTS` | no | — | API, worker | Comma-separated hosts the `http_request` tool, custom HTTP tools, knowledge URL sources and MCP servers may call, for example `api.example.com,billing.example.com`. Empty disables the tool. Hosts are matched exactly. |

Model provider keys are not environment variables: each workspace enters its own on the Connections
page. Create the master key once with `sh scripts/init-secrets.sh` and keep a copy; losing it makes
every saved secret unreadable, and database backups do not contain it.

Notes:
- `APP_ORIGIN` must match the exact scheme/host/port of the page making requests. A mismatch
  yields `403 FORBIDDEN_ORIGIN` on POST/PATCH/DELETE.
- The API normalises `postgres://` and `postgresql://` URLs internally; you do not need to add
  `+psycopg`.
- The secure-cookie default: `COOKIE_SECURE` wins when set; otherwise `NODE_ENV=production`
  enables `Secure`.

## Compose variables

`compose.yaml` sets these on the `api` service (the `worker` gets the two URLs it needs):

```yaml
DATABASE_URL: postgres://rand_app_app:rand_app_app@db:5432/rand_app
MIGRATION_DATABASE_URL: postgres://rand_app:rand_app@db:5432/rand_app
APP_DB_PASSWORD: rand_app_app
REDIS_URL: redis://redis:6379/0
NODE_ENV: production
PORT: '3001'
HOST: 0.0.0.0
APP_ORIGIN: http://localhost:8080
COOKIE_SECURE: 'false'
MASTER_ENCRYPTION_KEY: ${MASTER_ENCRYPTION_KEY:?run scripts/init-secrets.sh first}
```

`MASTER_ENCRYPTION_KEY` is interpolated from the repo-root `.env`. Every `docker compose` command
stops with a message until it is set.

And the `db` service uses the official image variables:

| Variable | Value in this repo |
|---|---|
| `POSTGRES_USER` | `rand_app` |
| `POSTGRES_PASSWORD` | `rand_app` |
| `POSTGRES_DB` | `rand_app` |

These are development defaults. Change them (and `DATABASE_URL`) for any real deployment.

## Frontend

There are no frontend environment variables. The app calls relative `/api/...` paths. In Docker,
nginx proxies them; in Vite development, `vite.config.ts` proxies `/api` to
`http://127.0.0.1:3001`.

## Host development example

Create `/Users/you/rand_app/.env` (never commit it):

```dotenv
DATABASE_URL=postgres://rand_app_app:rand_app_app@localhost:5432/rand_app
MIGRATION_DATABASE_URL=postgres://rand_app:rand_app@localhost:5432/rand_app
DATABASE_URL_TEST=postgres://rand_app:rand_app@localhost:5432/rand_app_test
HOST=127.0.0.1
PORT=3001
APP_ORIGIN=http://localhost:5173
NODE_ENV=development
RATE_LIMIT_ENABLED=true
ENABLE_DOCS=true
MASTER_ENCRYPTION_KEY=<from scripts/init-secrets.sh>
```

`npm run dev:api` supplies `DATABASE_URL` and `APP_ORIGIN` defaults even if `.env` is absent.

## Tests

`backend/tests/conftest.py` sets:

- `MIGRATION_DATABASE_URL` → the test database as owner (derived or from `DATABASE_URL_TEST`)
- `DATABASE_URL` → the same database as `rand_app_app`
- `RATE_LIMIT_ENABLED=false`
- `NODE_ENV=test`
- `MASTER_ENCRYPTION_KEY` → a random throwaway key

It creates `rand_app_test` if needed, runs Alembic, and refuses to truncate any database whose
name does not end in `_test`.
