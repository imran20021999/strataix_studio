# Deployment

The app is packaged as five Docker services (`web`, `api`, `worker`, `redis`, `db`). This guide assumes a single
Docker host; production hardening items are listed at the end.

## Build and start

```bash
# from the repository root
docker compose up -d --build
docker compose ps          # all five services should be healthy
```

The API container:
1. waits for Postgres to report healthy (Compose `depends_on`),
2. runs `alembic upgrade head` (idempotent; adopts an existing schema),
3. starts uvicorn on `0.0.0.0:3001`.

nginx is published on **8080** and proxies `/api` to `api:3001`. The API itself is not exposed.
The `/api/` location disables proxy buffering and raises the read timeout so Server-Sent Events
(live agent runs) stream through instead of arriving in one burst.

Verify:

```bash
curl -s http://localhost:8080/api/health
# {"ok":true,"db":true}
```

Before the first start, create the master encryption key, which Compose requires:

```bash
sh scripts/init-secrets.sh
```

Keep a copy of `.env` somewhere safe and separate from database backups: without the key, saved model
keys and tool headers cannot be decrypted. Live runs need a key for the agent's provider, added on
the Connections page.

## Deploying a change

```bash
npm run deploy        # detects whether web or api changed and rebuilds only that image
npm run deploy:api    # force API rebuild
npm run deploy:web    # force frontend rebuild
npm run deploy:all    # force both
```

The script targets the Docker Desktop socket with an isolated Docker config (see the credential
caveat in `CLAUDE.md`) and never touches the database. A changed service is recreated; the other
keeps running. Expect a few seconds of API downtime during an API recreate. Flow runs survive a
deploy: the worker hands them back to the queue at their next step (it may take up to 60 s to stop).

## Configuration

All runtime configuration is environment variables; see
[environment-variables.md](./environment-variables.md). Non-negotiable for a real deployment:

| Variable | Production value |
|---|---|
| `NODE_ENV` | `production` |
| `APP_ORIGIN` | the public origin, e.g. `https://studio.example.com` |
| `COOKIE_SECURE` | `true` (requires HTTPS) |
| `DATABASE_URL` | your managed Postgres URL (strong credentials) |
| `ENABLE_DOCS` | `false`, or put Swagger behind auth |
| `RATE_LIMIT_ENABLED` | `true` |
| `MASTER_ENCRYPTION_KEY` | 32 random bytes, base64, from a secret store |

Set them in `compose.yaml` (or an `env_file:`), not in the image.

## Production hardening checklist

- **TLS:** terminate HTTPS at a reverse proxy/load balancer in front of nginx, or add TLS to
  nginx. Then set `APP_ORIGIN=https://…` and `COOKIE_SECURE=true`. Cookies are `SameSite=Lax`
  and httpOnly.
- **App role:** set your own `APP_DB_PASSWORD` before the first migration and use it in
  `DATABASE_URL`; keep the owner URL only where migrations run.
- **Redis:** it has no password. Drop the `127.0.0.1:6379` port (only host tests need it) or set one.
- **Database:** use a strong password, do not publish 5432 to the host, and restrict network
  access to the API. Schedule `npm run backup` (see Backups below).
- **Secrets:** keep credentials out of images and the repo; inject via environment/secret
  manager. Rotate the dev defaults (`rand_app`/`rand_app`).
- **Docs:** disable `/api/docs` (`ENABLE_DOCS=false`) or protect it.
- **Rate limiting:** counters live in Redis, so all API instances share them. nginx sends the real
  client address (replacing any forwarded header) and uvicorn trusts it, so limits are per client. If
  Redis is unreachable the limiter lets requests through and logs a warning.
- **Scale:** `compose.yaml` starts 2 API and 2 worker replicas. Sessions are in Postgres and run
  events replay from Postgres, so any instance serves any request or stream; runs are claimed by an
  atomic lease, so a run is executed by one worker. Change `deploy.replicas` or use
  `docker compose up -d --scale api=3 --scale worker=3`. Migrations run once in the `migrate` service.
- **Resource limits:** add `deploy.resources`/`mem_limit` to Compose services; set Postgres
  connection limits (`pool_size=10` in `backend/app/db.py`).
- **Logging:** the API logs requests via uvicorn; ship container logs to your platform.
  Application errors are logged without request bodies or cookies.
- **Health:** both `db` and `api` define healthchecks; use them for restart/orchestration.

## Outbound URL blocking

Tools, MCP servers and web-page sources may only call hosts in `TOOL_HTTP_ALLOWED_HOSTS`, over https,
and only to public addresses: the name is resolved at call time and the call is refused if *any*
answer is loopback, private, link-local (including the 169.254.169.254 metadata address), reserved,
multicast or an IPv6 form that embeds one. The connection goes to the address that was checked.
Redirects are never followed. There is no override: an internal host cannot be called even if listed.

## Backups

```bash
npm run backup          # pg_dump (custom format) to backups/rand_app-<UTC stamp>.dump, keeps 14
npm run backup:verify   # restores the newest dump into a scratch database, compares the Alembic
                        # revision and every table's row count with the live one, then drops it
```

Schedule it, for example `0 3 * * * cd /path/to/rand_app && npm run backup`, and copy `backups/` off the
machine. A dump holds everything in Postgres (data, flow checkpoints, run events). Redis is not backed
up: queued runs are re-queued by the reaper. `.env` (the master key) is **not** in a dump: keep it
elsewhere. To restore into production: stop `api` and `worker`, create an empty database, run
`pg_restore -d <db> --no-owner <dump>`, start the services (the `migrate` service brings the schema to
the current revision).

## CI

`.github/workflows/ci.yml` runs on pushes and pull requests:

- **web:** Biome check, TypeScript typecheck, Vitest, production build
- **api:** Ruff lint + format check, mypy, pytest against a Postgres 17 service
- **docker:** builds both images (no push)

CI does not deploy. Deploy from the host with `npm run deploy`.

## Upgrade and rollback

1. Pull the new source, run `npm run deploy` (or `docker compose up -d --build`).
2. Migrations run automatically on API boot. They are forward-only; there is no automated
   downgrade. Back up before schema-changing releases.
3. Rollback options:
   - Re-checkout the previous source and rebuild (`npm run deploy:all`).
   - Or keep versioned image tags (`docker tag rand_app-api:latest rand_app-api:<sha>`) before
     deploying, then retag and `docker compose up -d --no-deps api`.
   - Database restores come from your backups; Alembic downgrades exist only for the baseline.

## Reset (destructive)

```bash
docker compose down -v   # deletes the Postgres volume
docker compose up -d --build
```

Never run this against a shared or production database.
