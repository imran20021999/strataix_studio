# Run locally

## Prerequisites

- **Docker Desktop** running (the containers use its engine).
- Optional for host development/tests: Node.js 26+, Python 3.13, Homebrew (macOS).

One secret is needed in a `.env` file at the repo root; create it once with
`sh scripts/init-secrets.sh`. Compose supplies every other variable. See
[environment-variables.md](./environment-variables.md) if you want to override them.

## Quick start (everything in Docker)

```bash
sh scripts/init-secrets.sh   # once
docker compose up -d --build
```

Then open **http://localhost:8080**.

| URL | What |
|---|---|
| http://localhost:8080 | the app |
| http://localhost:8080/api/docs | Swagger UI |
| http://localhost:8080/api/openapi.json | OpenAPI schema |
| http://localhost:8080/api/health | health check (`{"ok":true,"db":true}`) |
| localhost:5432 | Postgres 17 with pgvector (user/password/db: `rand_app` / `rand_app` / `rand_app`) |

Stop the stack:

```bash
docker compose down          # keep data
docker compose down -v       # DESTRUCTIVE: also deletes the database volume
```

### Ports and containers

| Service | Container | Container port | Host port |
|---|---|---|---|
| web (nginx) | `rand_app_web` | 80 | 8080 |
| api (FastAPI, 2 replicas) | `rand_app-api-1`, `-2` | 3001 | none (internal only) |
| worker (2 replicas) | `rand_app-worker-1`, `-2` | — | none |
| redis | `rand_app_redis` | 6379 | 127.0.0.1:6379 |
| db (Postgres + pgvector) | `rand_app_db` | 5432 | 5432 |

The API and worker connect to Postgres as `rand_app_app`, which row-level security restricts.
`rand_app` owns the database and is used for migrations.

Always browse `http://localhost:8080`, not `127.0.0.1:8080` — the API validates `Origin`.

## Live agent runs (optional)

Add your model keys on the **Connections** page (`/studio/connections`), one per provider. Each
workspace has its own, stored encrypted; they can be replaced or removed but never read back.
Knowledge tools also need the OpenAI key.

A provider without a key still shows in the editor, marked "no key", and its live runs return
`503 LIVE_RUN_DISABLED`. Every live run bills the provider's account — use a small model while
testing.

## Deploy after a change

```bash
npm run deploy        # rebuilds only web or api, whichever changed
npm run deploy:web    # force frontend
npm run deploy:api    # force backend
npm run deploy:all    # force both
```

The database is never rebuilt by these commands. The script records markers in `.deploy/`
(gitignored) and uses mtimes to decide.

## Host development (optional)

The frontend gets hot reload; the API can run on the host against the Docker database.

```bash
# once
npm --prefix frontend install
/opt/homebrew/bin/python3.13 -m venv .venv
.venv/bin/pip install -r backend/requirements-dev.txt

# terminal 1 — API on :3001
npm run dev:api

# terminal 2 — web on :5173 (proxies /api to :3001)
npm run dev
```

Apply migrations before the first host run (the Docker API normally does this on boot):

```bash
MIGRATION_DATABASE_URL=postgres://rand_app:rand_app@localhost:5432/rand_app \
  .venv/bin/alembic -c backend/alembic.ini upgrade head
```

If your `.env` sets `DATABASE_URL`, point it at `rand_app_app`; as `rand_app`, a superuser, the
API would skip row-level security.

Host dev uses `APP_ORIGIN=http://localhost:5173`, which `dev:api` sets for you.

A host API queues flow runs on the Docker Redis, so the Docker `worker` executes them (with the
worker's code and allowlist, not the host's). API tests need both `db` and `redis` running.

## Tests

```bash
npm test           # web (Vitest) then API (pytest)
npm run test:web
npm run test:api
npm run typecheck
npm run build
npm run lint       # Biome + Ruff + mypy
npm run format     # apply Biome + Ruff formatting
```

API tests create/migrate `rand_app_test` and truncate it between tests; they refuse to touch a
database whose name does not end in `_test`. See [testing.md](./testing.md).

## Database access

```bash
# psql inside the container (the owner sees every tenant)
docker exec -it rand_app_db psql -U rand_app -d rand_app

# backup / restore
npm run backup          # backups/rand_app-<stamp>.dump
npm run backup:verify   # restores the newest dump into a scratch database and compares
```

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| 502 from nginx | API not healthy: `docker ps`, `docker compose logs api` |
| Writes return 403 `FORBIDDEN_ORIGIN` | You opened `127.0.0.1` instead of `localhost`, or `APP_ORIGIN` does not match the browser origin |
| Login appears to succeed then `/me` is 401 | Cookie blocked: check `COOKIE_SECURE` (must be false on plain HTTP), and use the same host |
| `docker-credential-desktop` error while building | Docker CLI credential helper is missing; use `npm run deploy` (isolated config) or see the caveat in `CLAUDE.md` |
| Port 8080/5432 already in use | Stop the conflicting process or change the host port in `compose.yaml` |
| API can't reach the DB | Check `docker compose ps`; the API waits for a healthy DB |
| Migrations not applied | `docker compose logs api` for Alembic output; or `npm run db:migrate` |

## Database image (pgvector)

The `db` service builds `docker/Dockerfile.db`: `postgres:17-alpine` with pgvector compiled from
the vendored source in `docker/vendor/`, so the build needs no downloads and the existing data
volume keeps working. `npm run deploy` rebuilds it only when that Dockerfile or the vendored
tarball changes. Migration 0006 runs `CREATE EXTENSION vector`.
