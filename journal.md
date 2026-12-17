# Journal

Every change to this codebase is recorded here — features, bug fixes, refactors, styling,
configuration, dependencies, documentation, tests, and deploys, no matter how small.

**Rules**
- Newest entries go at the **top**.
- Add an entry before finishing any change; related edits can share one entry.
- Never delete or rewrite history. Corrections are new entries.
- Include enough detail to answer "what changed, where, and how was it verified".

**Entry format**
```
## YYYY-MM-DD HH:MM TZ — short title
- **Type:** feature | fix | refactor | style | docs | test | config | deps | deploy | chore
- **Summary:** what changed and why
- **Files:** key paths (not exhaustive)
- **Verification:** commands run, tests passed, deploy result
```

The journal starts on 2026-11-27. Work earlier that day is summarized below as milestones.

---

## 2026-12-17 18:30 IST — Landing page: motion sync and hash scroll fix

- **Type:** feature / bug fix (frontend)
- **Summary:** Hero run-trace rows now highlight in step with the canvas nodes (same 7 s cycle and delays). In the "One canvas" diagram the worker, models/tools and run-trace nodes pulse as the travelling dots arrive, and result dots leave just after the request arrives. Opening the page with a `#section` hash now scrolls to that section on first load (`useHashScroll`), and sections already scrolled past are shown instead of staying hidden (`useReveal`). Reduced-motion rules already cover the new animations.
- **Files:** `frontend/src/lib/{useHashScroll.ts,useReveal.ts}` (+tests), `frontend/src/pages/LandingPage.tsx` (+test), `frontend/src/styles/{landing-canvas,landing-ref}.css`.
- **Verification:** see deploy line.

## 2026-12-17 17:30 IST — Hero blue light restored, as on the reference

- **Type:** styling
- **Summary:** Page glow (selector made specific enough to beat the light-theme rule; lights now sit at z-index 0 above the body background so they are visible) is back to blue top left and violet top right (token-based, both themes), plus a soft blue halo behind the hero studio window, matching the reference page at localhost:8090.
- **Files:** `frontend/src/styles/landing-canvas.css`.
- **Verification:** lint clean; deployed web, `/api/health` ok; checked in the built-in browser.

## 2026-12-17 17:00 IST — Landing page made wider

- **Type:** styling
- **Summary:** Page container widened from 1120 px to 1360 px (header aligned to it), hero title scales up to 68 px, FAQ column 880 px.
- **Files:** `frontend/src/styles/{landing,landing-motion,landing-ref}.css`.
- **Verification:** lint clean; deployed web, `/api/health` ok.

## 2026-12-17 16:30 IST — Landing page restructured after the reference page

- **Type:** feature / redesign (frontend)
- **Summary:** Landing page rebuilt in the style of the reference page at localhost:8090: section nav in the header (How it works, Features, Workspaces, Quick start, FAQ) with smooth scrolling; pill badge, faint grid behind the hero; hero mock is now a studio window (flow canvas, "v3 published", Run, live run trace) with two floating status chips; a "One canvas. Nothing in your way." pipeline diagram (flow → worker → models and MCP tools, request/result dots, run trace below); feature cards with gradient edge; Workspaces and roles split section with a role chain; Quick start steps with an animated terminal; FAQ accordion (native details); closing call-to-action panel. Copy describes only what the product does today. Removed the old four-step section, standalone run preview, pill diagram and their CSS.
- **Files:** `frontend/src/components/landing/{LandingSections,LandingBlocks,HeroMock}.tsx`, `helpers.ts`, `content.ts`, `frontend/src/pages/LandingPage.tsx` (+test), `frontend/src/styles/{landing-ref,landing-canvas,landing-motion,landing-motion2,landing}.css`, `frontend/src/main.tsx`.
- **Verification:** web tests 186 passed, typecheck and lint clean; `npm run deploy:web`, `/api/health` ok; checked in the built-in browser (light, desktop width): hero, diagram, workspaces, quick start and FAQ render; floating chips moved outside the window so they do not cover text. Not checked: dark theme, mobile, reduced motion. Known gap: opening the page with a `#section` hash does not scroll to it on first load (links on the page work).

## 2026-12-17 15:00 IST — Landing page: blue glow replaced by a flow canvas

- **Type:** feature / styling
- **Summary:** Removed the drifting blue orb (and the old pill diagram) and trimmed the page glow to one faint light at the top left. The hero is now two columns: copy on the left, an animated flow-canvas illustration on the right (editor bar with "Run", dotted board, four step nodes that float and light up in turn, links with flowing dashes). Run preview and provider strip sit below. Stacks to one column under 860 px; motion obeys `prefers-reduced-motion`.
- **Files:** `frontend/src/components/landing/{LandingSections.tsx,content.ts}`, `frontend/src/styles/{landing-canvas.css,landing-motion.css,landing-motion2.css,landing.css}`, `frontend/src/main.tsx`.
- **Verification:** web tests 185 passed, typecheck and lint clean; deploy and browser check below.

## 2026-12-17 14:00 IST — Landing page: more motion

- **Type:** feature (frontend, styling)
- **Summary:** Scroll progress bar at the top; the hero title reveals word by word (blur and rise); the orb, run preview and diagram drift against the pointer (CSS `translate`, fed by `--px`/`--py`); provider chips bob out of step; a light travels along a connector line above the four canvas steps; cards scale slightly on hover. All covered by the reduced-motion rules (parallax `translate` also reset); connector hidden below 860 px.
- **Files:** `frontend/src/components/landing/LandingSections.tsx`, `frontend/src/pages/LandingPage.tsx` (+test), `frontend/src/styles/landing-motion2.css`, `frontend/src/main.tsx`.
- **Verification:** web tests 185 passed, lint and typecheck clean; `npm run deploy:web`, `/api/health` ok; checked in the built-in browser (light): progress bar, sticky header and connector light work. Node dots on cards were dropped (clipped by card overflow).

## 2026-12-17 13:30 IST — Intro uses the full Strataix wordmark

- **Type:** styling fix
- **Summary:** The intro showed the narrow SX monogram; it now shows the full STRATAIX wordmark large (up to 420 px) with a blur-in, a light sheen sweep, an "AI Studio" caption and the progress line. Also fixed the overlay's positioning (`.landing > .intro`) so it covers the page.
- **Files:** `frontend/src/components/landing/IntroSplash.tsx`, `frontend/src/styles/landing-intro.css`.
- **Verification:** web tests 184 passed, typecheck clean; redeployed web, `/api/health` ok.

## 2026-12-17 13:00 IST — Landing page intro animation

- **Type:** feature (frontend, styling)
- **Summary:** A full-screen Strataix intro (mark with expanding rings, wordmark reveal, gradient progress line, then a fade out, about 2.2 s) plays before the landing page. It runs once per browser session (`sessionStorage` key `sx-intro-seen`), is skipped under `prefers-reduced-motion`, is hidden from assistive tech and can be dismissed with a click.
- **Files:** `frontend/src/components/landing/IntroSplash.tsx` (+test), `frontend/src/styles/landing-intro.css`, `frontend/src/pages/LandingPage.tsx`, `frontend/src/main.tsx`.
- **Verification:** web tests 184 passed, typecheck and lint clean; deploy result in the next step.

## 2026-12-17 12:20 IST — Landing page header fix

- **Type:** bug fix (styling)
- **Summary:** The sticky header was overridden by `.landing > :not(...)` (position: relative); selector made more specific. Scrolled background raised to 88% opacity so content does not bleed through. Redeployed web; checked in the built-in browser (light theme): header stays pinned and blurs.
- **Files:** `frontend/src/styles/landing-motion.css`.
- **Verification:** `/api/health` ok after `npm run deploy:web`.

## 2026-12-17 12:00 IST — Landing page: sticky header, run preview, provider strip

- **Type:** feature (frontend, styling)
- **Summary:** Header is now sticky and blurs once the page scrolls; hero gains an illustrative run-panel preview whose trace lines appear one by one (decorative, hidden from assistive tech), a "Works with" provider strip (the five supported providers), and a pointer-following spotlight on cards. Reduced-motion rules already cover the new animations.
- **Files:** `frontend/src/components/landing/{LandingSections.tsx,content.ts}`, `frontend/src/styles/landing-motion.css`, `frontend/src/pages/LandingPage.test.tsx`.
- **Verification:** web tests, typecheck, lint pass; deploy result below.

## 2026-12-17 11:00 IST — Landing page motion and animation

- **Type:** feature (frontend, styling)
- **Summary:** The public landing page now has staged hero entrance, a drifting gradient orb, a shimmering accent word, a flow diagram that draws in with a dot travelling along each link, scroll-triggered section and staggered card reveals, and hover lift/glow on cards and buttons. All motion is switched off under `prefers-reduced-motion`; content stays visible if `IntersectionObserver` is missing. Colours use `--sx-*` tokens only, so both themes work.
- **Files:** `frontend/src/lib/useReveal.ts` (+test), `frontend/src/styles/landing-motion.css`, `frontend/src/components/landing/LandingSections.tsx`, `frontend/src/main.tsx`.
- **Verification:** web tests 181 passed, typecheck and lint clean (two Biome warnings for `!important` in the reduced-motion block, intentional).

## 2026-12-16 21:30 IST — Milestone 11 deployed and checked
- **Type:** deploy
- **Summary:** `npm run deploy:all` (api 2, worker 2, web rebuilt; no migration). Live check with temporary
  accounts, deleted afterwards: wrong current password gives `400 WRONG_PASSWORD`; after a change the
  device that changed it stays signed in, the other gets 401, and the old password no longer signs in;
  workspace read shows name, size and limits 25 / 300 / 100,000 / 5; owner rename works and an invited
  viewer sees the new name but gets 403 on rename.
- **Verification:** `/api/health` ok, all containers healthy, lint, typecheck and build clean.
  Not checked: the Settings page itself in a browser (unit tests only), revoke-others over HTTP live
  (API test only).

---

## 2026-12-16 21:00 IST — Account and workspace settings (milestone 11)
- **Type:** feature
- **Summary:** Any signed-in user can change their password (other devices are signed out, this one
  stays) or sign out other devices; every role can read the workspace's name, size and run limits; owners
  can rename the workspace. New Settings page at `/studio/settings` (nav item for everyone); the sidebar
  shows workspace name and role. A wrong current password returns 400, not 401, so the client does not
  treat it as an expired session. No migration: `tenants` and `sessions` were already granted and
  tenant-bound.
- **Files:** `routes/account.py`, `routes/workspace.py`, `services/account.py`, `services/workspace.py`,
  `account_schemas.py`, `repositories/{sessions,users}.py`, `middleware.py` (auth rate limit),
  `frontend/src/pages/studio/SettingsPage.tsx`, `auth/AuthContext.tsx` (`refreshUser`), `styles/studio/settings.css`.
- **Verification:** API 430 tests, web 179 tests. Deploy and live check in the next entry.

---

## 2026-12-16 19:30 IST — Git repository created and pushed
- **Type:** chore
- **Summary:** The project was not under version control. Ran `git init -b main`, committed everything
  as one commit (`77cd611`, 325 files) and pushed to the public repo
  `github.com/imran20021999/strataix_studio`. `.gitignore` now keeps a `.env.example` template
  (`!.env.example`); `.env`, `backups/`, `.venv/`, `.deploy/` and `settings.local.json` stay ignored.
- **Files:** `.gitignore`, `journal.md`
- **Verification:** staged files scanned for key and token patterns (none found); `git push` created
  `origin/main`. This entry itself is not yet committed.

---

## 2026-12-16 18:45 IST — Milestone 10 deployed and checked
- **Type:** deploy
- **Summary:** `npm run deploy:all` (migration 0012 ran in `migrate`; api 2, worker 2, web rebuilt), then
  `deploy:web` again after hiding the dashboard's "New agent" button from viewers (found in the browser).
  Checked live with temporary accounts, deleted afterwards: owner invites a viewer and a member; both accept
  by link; reusing a link gives `404 INVALID_INVITE`; viewer sees the shared agents but gets 403 on create
  and on `/members`; member creates an agent but gets 403 on connections; last owner cannot be demoted
  (`409 LAST_OWNER`); removing a member signs them out and the owner keeps their agent. Browser: viewer
  editor is read-only with a notice, no Members nav; owner sees the Members page.
- **Files:** `frontend/src/pages/studio/OverviewPage.tsx`, `ReadOnly.test.tsx`.
- **Verification:** `/api/health` `{"ok":true,"db":true}`, all containers healthy, `npm run lint` clean,
  web tests 172 passed. Not checked: email delivery (none exists), the invite page in the browser (API
  and unit tests only), 768 px layout of the Members page.

---

## 2026-12-16 17:30 IST — Roles and invites (milestone 10)
- **Type:** feature
- **Summary:** Workspaces now hold several people with Owner / Member / Viewer roles. Everything in a
  workspace is shared (agents, flows, tools, runs); `user_id` now means "created by". Owners and members
  build; viewers read and may run; only owners manage connections, members and invites. Invites are
  one-time links for new accounts (only the token hash is stored, shown once, 7 days). Last owner is
  protected; removing a member signs them out and hands their work to the owner. UI: Members page
  (owners), `/invite/:token` page, read-only editors and hidden create buttons by role.
- **Files:** `alembic/versions/0012_add_roles_invites.py`, `services/permissions.py`, `deps.py`,
  `routes|services|repositories/members.py`, `member_schemas.py`, write routes in `routes/*`,
  `frontend/src/pages/studio/MembersPage.tsx`, `pages/InvitePage.tsx`, `lib/permissions.ts`,
  `lib/usePermission.ts`, `auth/guards.tsx`, editors and list pages.
- **Verification:** API 414 tests, web 171 tests, `npm run lint`, `typecheck`, `build` clean. Deploy and
  browser check: see the next entry.

---

## 2026-12-16 15:40 IST — Public landing page (milestone 9)
- **Type:** feature
- **Summary:** `/` now shows a landing page to signed-out visitors (hero, how it works, the four canvas
  steps, capabilities, final call to action, footer) with links to sign-up and sign-in and the theme
  toggle; signed-in users still go to `/studio`. Copy lives in `components/landing/content.ts` and only
  describes what exists. The auth pages' brand lockup now links to `/`. Page title and description cover
  the product. Frontend only.
- **Files:** `frontend/src/pages/LandingPage.tsx`, `components/landing/*`, `styles/landing.css`,
  `router.tsx` (`RootPage`), `components/auth/AuthShell.tsx`, `index.html`, `main.tsx`; docs
  `CLAUDE.md`, `doc/architecture.md`, `doc/testing.md`.
- **Verification:** `npm run lint`, `typecheck`, `build` clean; web tests 156 passed (4 new). `deploy:web`,
  `/api/health` ok. Browser: `/` renders at 1440 and 375 px with no horizontal overflow, theme toggle
  works, links point to `/signup` and `/login`. Signed-in redirect is covered by a unit test, not the
  browser. No commit or push.

## 2026-12-16 10:30 IST — Hardening and deployment (milestone 8)
- **Type:** feature
- **Summary:** (1) **URL blocking:** new `tools/url_guard.py` with guarded httpx transports (sync and
  async). Every tool, MCP and web-page request now resolves the host at call time, refuses it if any
  answer is private, loopback, link-local (metadata), reserved, multicast or an embedded-IPv4 IPv6 form,
  and connects to the checked address (closes DNS rebinding); redirects stay off. Saving an MCP server or
  custom tool at `localhost` or a private IP literal is refused. (2) **Backups:** `scripts/backup.sh`
  (`npm run backup`) and `scripts/restore-check.sh` (`npm run backup:verify`, restores into a scratch
  database and compares revision and row counts). (3) **Instances:** compose runs 2 `api` + 2 `worker`
  replicas; migrations moved to a one-shot `migrate` service (the API no longer holds owner credentials);
  nginx re-resolves `api`, sends the real client address; the rate limiter moved to Redis (shared, fails
  open); uvicorn trusts the forwarded address; `deploy.sh` runs `migrate` first.
- **Files:** `backend/app/tools/{url_guard,http_request,mcp_client,custom_http}.py`,
  `services/mcp_url.py`, `middleware.py`, `main.py`, `compose.yaml`, `docker/nginx.conf`,
  `scripts/{backup,restore-check,deploy}.sh`, `package.json`, tests `test_url_guard.py`,
  `test_rate_limit.py`, `test_worker_recovery.py`, docs `CLAUDE.md`, `doc/{architecture,deployment,
  run-locally,testing}.md`.
- **Verification:** `npm run lint` clean; API tests 386 passed. Backup written (74 KB) and
  `backup:verify`: "restored 20 tables, revision and row counts match" (revision 0011). `deploy:all`:
  migrate exited 0, api-1/2 and worker-1/2 healthy, `/api/health` ok; 20 health calls split 12/15 across
  both API replicas; killing api-1 left 6/6 requests at 200; killed worker-1 and api-1 were brought back
  with `up -d`. Not done: a live browser run while killing a replica (worker-kill recovery is covered by
  the process-kill tests); TLS, managed Postgres and off-machine backups need your infrastructure. No
  commit or push.

## 2026-12-15 13:30 IST — Canvas and run screens (milestone 7)
- **Type:** feature
- **Summary:** A user now builds, publishes and runs a flow in the browser. The canvas has four steps
  in one line (Input, Agent, MCP tool, Output); an Agent step is a saved agent or set up on the step
  (model key, model, prompt, MCP tools); text fields insert `{{input}}` / `{{nodes.<id>}}` chips. Save
  keeps the draft in `workflows.graph`; **Publish** saves, checks the flow (mirroring the server) and
  posts the flow document. The run panel takes an input, starts a run on the published version (and
  says when the canvas differs), follows it live with `api.watch()` over `EventSource` (resumes with
  `Last-Event-ID`), shows steps, tool calls, result, error and tokens as plain text only, keeps a run
  history and replays old runs. Nodes light up as they run. Old drafts load: `start` becomes `input`;
  `tool`/`condition` steps are dropped with a notice. The fake browser run (`simulate.ts`) and
  `/api/workflows/{id}/runs` are removed (table `workflow_runs` left in place). New reads:
  `GET /api/flows/{id}/published` and `GET /api/flows/{id}/runs`; MCP tool discovery now lists each
  tool's arguments. The canvas re-fits when a step is added or removed. Run-panel CSS moved to
  `styles/studio/run.css`.
- **Files:** `backend/app/{schemas,flow_schemas,presenters}.py`, `routes/flows.py`,
  `services/flow_{runs,versions}.py`, `repositories/flows.py`; `frontend/shared/graph.ts`,
  `frontend/src/workflow/*` (graph, validate, flowDocument, runView, useFlow*), `components/workflow/*`,
  `pages/studio/WorkflowEditorPage.tsx`, `api/{client,endpoints,types}.ts`, `lib/mcpArguments.ts`,
  `styles/studio/run.css`; docs `CLAUDE.md`, `doc/{architecture,api,testing}.md`.
- **Verification:** `npm run lint`, `typecheck`, `build` clean; `npm test` web 152 / API 325 passed.
  `npm run deploy:all` (then `deploy:web` twice for the canvas fit and intro label); `/api/health` ok,
  all services healthy. In the built-in browser on `localhost:8080` with a temporary account: empty
  canvas Publish lists the problem; Input → Output published (v1) and run **succeeded**, output shown
  as plain text (`<b>` not rendered); Input → Agent → Output with a fake model key published (v2) and
  run **failed on the Agent step** with "The server's model key was rejected."; after reload the
  history and the open run replayed; light and dark themes checked. The temporary account and its data
  were deleted. **Not verified:** a run with a real model and a real MCP server (needs the user's key
  and a server whose host is in `TOOL_HTTP_ALLOWED_HOSTS`). No commit or push.

## 2026-12-15 09:31 IST — Deploy: run events and live streaming
- **Type:** deploy
- **Summary:** Backed up the database, rehearsed migration 0011 up and down on a copy (row counts
  unchanged, scratch copy dropped), then `npm run deploy:all` (2026-12-14). Migration 0011 applied to
  the live database. The deploy took much longer than usual, apparently because the computer slept.
- **Verification:** `npm run lint`, `typecheck`, `build`; `npm test` (web 91, API 319). All services
  healthy, `/api/health` ok. Through nginx on `localhost:8080` with a temporary account and a fake
  model key: a stream opened with the worker stopped sent a keep-alive, then `start` arrived on it
  once the worker started; reconnecting with `Last-Event-ID: 1` returned exactly events 2 to 5, ending
  in `done` "key rejected"; nothing newer gave `204`; signed out gave `401`. The temporary account was
  deleted and the worker is running. No run with a real model.

## 2026-12-14 15:20 IST — Run events and live streaming (milestone 6)
- **Type:** feature
- **Summary:** Each run records numbered events (start, node, message, usage, tool, done) in
  `run_events`; `GET /api/runs/{id}/events` streams them over SSE and resumes from
  `Last-Event-ID`. Redis only announces that there are new events. Tool events and `done` commit
  with the change they report. 5 streams per user, 5 minutes per connection. SSE framing moved to
  `app/sse.py`, shared with agent test runs (their `Connection` header was dropped). The API now
  shuts down within 5 s even with streams open.
- **Files:** `backend/app/{run_stream,sse}.py`, `backend/app/routes/{run_events,agents,flows}.py`,
  `backend/app/services/{run_events,run_control,run_execution,flow_runs}.py`,
  `backend/app/repositories/run_events.py`, `backend/app/engine/{control,compiler}.py`,
  `backend/alembic/versions/0011_add_run_events.py`, `docker/Dockerfile.api`, `backend/tests/`,
  `doc/`, `CLAUDE.md`
- **Verification:** includes a reconnect test against a real server; see the deploy entry for the
  full check results. Not tested with a real model.

## 2026-12-14 14:58 IST — Deploy: run queue and recovery
- **Type:** deploy
- **Summary:** Backed up the database, rehearsed migration 0010 up and down on a copy (row counts
  unchanged, scratch copy dropped), then `npm run deploy:all`. Migration 0010 applied to the live
  database.
- **Verification:** `npm run lint`, `typecheck`, `build`; `npm test` (web 91, API 309). `/api/health`
  ok; api, worker, redis and db healthy. Over the real API with a temporary account and a fake model
  key: publish; start with the worker stopped (stayed `queued`; repeating the `Idempotency-Key`
  returned the same run); start the worker → `failed`, "key rejected". The temporary account was
  deleted and the worker is running. No run with a real model.

## 2026-12-14 14:56 IST — Run queue, crash recovery, safe retries and limits (milestone 5)
- **Type:** feature
- **Summary:** Flow runs are queued on a Redis Stream and executed by the worker under a lease; a
  reaper re-queues abandoned runs (3 attempts). A tool call ledger returns stored results instead of
  repeating calls; a cut-off call is retried only if the tool is read-only, else `needs_review`.
  Per-run limits (25 steps, 300 s, 100,000 tokens), 5 concurrent runs per workspace, cancel, and a
  hand-back on shutdown. New API: publish, start (with `Idempotency-Key`), read and cancel runs.
  Redis is now published on 127.0.0.1:6379 for tests (the container was recreated for this).
- **Files:** `backend/app/{queue,flow_schemas}.py`, `backend/app/routes/flows.py`,
  `backend/app/services/{run_execution,run_control,flow_runs}.py`, `backend/app/engine/control.py`,
  `backend/app/worker/{main,consumer,reaper,execute}.py`, `backend/app/tools/`,
  `backend/alembic/versions/0010_add_run_queue.py`, `compose.yaml`, `backend/tests/`, `doc/`,
  `CLAUDE.md`
- **Verification:** includes tests that SIGKILL a real worker process mid-run; see the deploy entry
  for the full check results. Not tested with a real model.

## 2026-12-14 14:39 IST — Deploy: flow engine
- **Type:** deploy
- **Summary:** Backed up the database, rehearsed migration 0009 up and down on a copy (row counts
  unchanged), then `npm run deploy:all`.
- **Verification:** `/api/health` ok; api, worker, redis and db healthy; the image has `meteorjson`
  and no `orjson`. In the worker, a temporary account published a flow and ran it with a fake model
  key: the run failed with "The server's model key was rejected." and saved its checkpoints. The
  account was deleted. A successful run with a real model has not been tried.

## 2026-12-14 14:37 IST — Flow engine: format, compiler and worker entry (spec milestone 4)
- **Type:** feature
- **Summary:** JSON flows (input, agent, MCP tool, output) can be published and executed: LangGraph
  with its Postgres checkpointer, LangChain for models and MCP. An agent step names a saved agent or
  defines one inline. Migration 0009 adds `flow_versions`, `runs` and the checkpoint tables with
  row-level security. Model error messages are now shared by test runs and flows. `compose.yaml` now
  passes `TOOL_HTTP_ALLOWED_HOSTS` to the containers (before, tools could reach no host in Docker),
  and restricts checkpoint deserialization and turns LangSmith tracing off. No API or screen yet.
- **Files:** `backend/app/engine/`, `backend/app/services/flow_{runs,versions,steps}.py`,
  `backend/app/worker/execute.py`, `backend/alembic/versions/0009_add_flow_runs.py`,
  `backend/requirements.txt`, `compose.yaml`, `pyproject.toml`, `CLAUDE.md`, `doc/`
- **Verification:** `npm run lint`, `npm run typecheck`, 91 web tests, 277 API tests and
  `npm run build` passed. No real provider was called.

## 2026-12-14 14:07 IST — Deploy: encrypted connections, and key dialog polish
- **Type:** deploy
- **Summary:** At the owner's request, generated `MASTER_ENCRYPTION_KEY` with
  `scripts/init-secrets.sh`, backed up the database, then `npm run deploy:all` (migration 0008).
  Fixed the key dialog's title grammar and the spacing above its buttons, then `npm run deploy:web`.
- **Files:** `frontend/src/components/connections/KeyDialog.tsx`,
  `frontend/src/styles/studio/editors.css`
- **Verification:** `/api/health` ok; api, worker, redis and db healthy. A temporary account saved a
  fake model key and MCP header: neither appeared in any response or API log, both were stored
  encrypted, and the app role without a tenant saw 0 connections. The Connections page was viewed
  in the browser. The account was deleted. A live run with a real key has not been tried. Lint,
  typecheck and web tests passed after the dialog fix.

## 2026-12-14 14:04 IST — Deploy attempt stopped: master key missing
- **Type:** deploy
- **Summary:** `npm run deploy:all` stopped before building or recreating anything because Compose
  found no value for `MASTER_ENCRYPTION_KEY`. The running containers are unchanged.
- **Verification:** Compose reported the missing variable for `api` and `worker`.

## 2026-12-14 14:02 IST — Encrypted connections (spec milestone 3)
- **Type:** feature
- **Summary:** Model keys and MCP servers are now per workspace, entered on a new Connections page
  and stored with AES-256-GCM under `MASTER_ENCRYPTION_KEY`. Server `.env` provider keys are no
  longer read. HTTP tool headers are encrypted too and come back masked; moving a saved header to a
  new URL or host requires typing it again. Model, gateway and embedder caches are keyed by a hash
  of the key, so workspaces do not share model lists.
- **Files:** `backend/app/crypto.py`, `backend/alembic/versions/0008_add_connections.py`,
  `backend/app/services/connections.py`, `backend/app/routes/connections.py`, `backend/app/deps.py`,
  `frontend/src/pages/studio/ConnectionsPage.tsx`, `scripts/init-secrets.sh`, `compose.yaml`, `doc/`
- **Verification:** `npm run lint`, typecheck and build passed; web 91 and API 230 tests passed.
  Migration 0008 rehearsed on a scratch copy of the database (upgrade, downgrade, upgrade). Backup
  in `~/rand_app_backups/`. Not deployed yet: `MASTER_ENCRYPTION_KEY` is not set, which the owner
  does with `scripts/init-secrets.sh`. CI not run (the folder is not a git repository).

## 2026-12-14 12:07 IST — Deploy: skeleton gap and tenants
- **Type:** deploy
- **Summary:** Backed up the database to `~/rand_app_backups/`, rehearsed migration 0007 (upgrade,
  downgrade, upgrade) on a scratch copy, then `npm run deploy:all`. api and worker recreated, redis
  added, web and db unchanged.
- **Verification:** `/api/health` ok; api, worker, redis and db healthy; as `rand_app_app` with no
  tenant, users/agents/workflows return 0 rows; the API process has no owner URL; a temporary second
  account saw no agents, workflows or tools and was deleted afterwards. Signing in with the existing
  account was not checked (no password).

## 2026-12-14 12:07 IST — Adapt to spec: Redis and worker, tenants, row-level security, Argon2
- **Type:** feature
- **Summary:** Milestones 1 and 2 of `doc/spec.md`. Added Redis and an idle worker. Added tenants
  (one per account), `tenant_id` and RLS on every table, the restricted role `rand_app_app`
  (migrations alone use the owner), and Argon2id passwords with rehash of scrypt hashes on login.
  Fixed during rehearsal: host migrations with only `MIGRATION_DATABASE_URL` failed.
- **Files:** `backend/alembic/versions/0007_add_tenants_rls.py`, `backend/app/tenancy.py`,
  `backend/app/worker/`, `backend/app/security.py`, `compose.yaml`, `doc/`, `CLAUDE.md`
- **Verification:** `npm run lint`, typecheck and build passed; web 88 tests, API 200 tests passed.
  CI not run (the folder is not a git repository).

## 2026-12-03 17:10 IST — Deploy: provider-hosted code interpreter
- **Type:** deploy
- **Summary:** `npm run deploy` rebuilt the api and web images; db untouched.
- **Verification:** `npm run lint` clean, `npm run typecheck` clean, web 88/88 and API 173/173
  tests pass; `/api/health` → `{"ok":true,"db":true}`, web root 200.

## 2026-12-03 17:00 IST — Provider-hosted code interpreter
- **Type:** feature
- **Summary:** The built-in `code_interpreter` tool is now real for Anthropic agents via the
  provider's code execution server tool (`code_execution_20260521`), reusing the web-search plumbing
  (`hostedTools`, `provider_content` replay, `tool:start`/`tool:end`). Code runs in Anthropic's
  sandbox, never on our server. Progress names are normalised to `code_interpreter`; results are
  summarised by exit code and output size. With web search also on, search uses
  `web_search_20250305` so only one sandbox exists. Other providers show it as "Not available".
- **Key files:** `backend/app/llm_hosted.py`, `backend/app/llm.py`, `backend/app/providers.py`,
  `frontend/src/components/agents/AgentToolPicker.tsx`, `frontend/shared/constants.ts`,
  `backend/tests/test_code_interpreter.py`, `backend/tests/test_providers.py`,
  `AgentToolPicker.test.tsx`, `doc/api.md`, `doc/architecture.md`, `doc/design-code-tools.md`,
  `CLAUDE.md`.
- **Verification:** see the deploy entry above; not yet exercised against the live Anthropic API.

## 2026-12-03 16:30 IST — Draft design: code tools
- **Type:** docs
- **Summary:** Draft security design for the last tool phase. It splits it into (A) the built-in Code interpreter run by the provider (Anthropic code execution, same plumbing as web search) and (B) user-written Python code tools run in a new `sandbox` service: no network, no secrets, read-only root, capabilities dropped, reached through a unix socket; each job runs as its own uid with rlimits and is killed and cleaned up afterwards. (B) stays behind `CODE_TOOLS_ENABLED=false`, and must not be enabled on a public host without gVisor or a microVM. Includes the threat model, limits, escape test suite and open questions. Nothing built.
- **Files:** `doc/design-code-tools.md`, `doc/README.md`
- **Verification:** Docs only; no code or deploy changes.

## 2026-12-03 16:10 IST — Deploy: provider-hosted web search
- **Type:** deploy
- **Summary:** `npm run deploy` rebuilt api and web; db unchanged, no migration.
- **Files:** (none)
- **Verification:** `/api/health` returned `{"ok":true,"db":true}`; web 200; the api container reports Anthropic `hosted_tools == ['web_search']`.

## 2026-12-03 16:00 IST — Provider-hosted web search
- **Type:** feature
- **Summary:** The built-in `web_search` tool now works on Anthropic agents through Claude's server-side search tool (`web_search_20260209` on Opus 4.6+/Sonnet 4.6+/Fable/Mythos, `web_search_20250305` otherwise; at most 5 searches per round). Searches stream as `tool:start`/`tool:end` frames. Rounds containing server-tool blocks are replayed verbatim (`AssistantTurn.provider_content`), and `pause_turn` is resumed by sending that content back. `GET /api/providers` gains `hostedTools`; other providers do not host search, so the agent editor shows "Not available with <provider> models" and blocks choosing it (an existing selection can still be cleared). Code interpreter and retrieval remain unexecuted.
- **Files:** `backend/app/llm.py`, `backend/app/llm_hosted.py`, `backend/app/providers.py`, `backend/app/services/live_runs.py`, `backend/app/services/providers.py`, `backend/app/routes/providers.py`, `backend/app/schemas.py`, `backend/tests/test_web_search.py`, `backend/tests/test_live_runs.py`, `backend/tests/test_providers.py`, `frontend/src/components/agents/AgentToolPicker.tsx`, `frontend/src/components/agents/AgentToolPicker.test.tsx`, `frontend/src/pages/studio/AgentEditorPage.tsx`, `frontend/src/api/types.ts`, `frontend/shared/constants.ts`, `doc/api.md`, `doc/architecture.md`, `CLAUDE.md`
- **Verification:** `npm run lint` clean; `npm run typecheck`; backend 167 tests (new `test_web_search.py`: tool version per model, request shape, progress events, verbatim replay, pause_turn resume, mixed client/server tools, non-Anthropic providers never asked) and frontend 87 tests (4 new) pass. Not tried against the live Anthropic API.

## 2026-12-03 15:05 IST — Deploy: MCP server tools
- **Type:** deploy
- **Summary:** First `npm run deploy` failed in the api image build (PyPI download dropped mid-file, `IncompleteRead`); the previous api container kept serving. Re-ran `npm run deploy:api` (succeeded, `mcp` 1.30.0 in the image) and `npm run deploy:web`. db unchanged, no migration.
- **Files:** (none)
- **Verification:** `/api/health` returned `{"ok":true,"db":true}`; web 200; `POST /api/tools/mcp/discover` unauthenticated returns 401.

## 2026-12-03 14:45 IST — MCP server tools
- **Type:** feature
- **Summary:** New tool kind `mcp`: a saved Model Context Protocol server (https URL + optional headers). At run start the server's tools are listed and each becomes `<tool>__<serverTool>` with the server's schema; calls go through the official `mcp` SDK (streamable HTTP, fresh connection per call, allowlisted hosts only, no redirects, 15 s timeout, 50 tools, 8,000-char results). Unreachable servers are left out of the run. `POST /api/tools/mcp/discover` lists a server's tools; the editor's "Test connection" uses it. New dependency `mcp>=1.9,<2`.
- **Files:** `backend/app/tools/mcp_client.py`, `backend/app/tools/mcp_tool.py`, `backend/app/services/mcp_discovery.py`, `backend/app/services/custom_tools.py`, `backend/app/services/tool_runtime.py`, `backend/app/services/live_runs.py`, `backend/app/deps.py`, `backend/app/routes/tools.py`, `backend/app/schemas.py`, `backend/app/presenters.py`, `backend/requirements.txt`, `backend/tests/test_mcp_tools.py`, `backend/tests/mcp_helpers.py`, `frontend/src/components/tools/McpServerFields.tsx`, `frontend/src/pages/studio/SimpleToolEditor.tsx`, `frontend/src/pages/studio/ToolEditorPage.tsx`, `frontend/src/pages/studio/ToolsPage.tsx`, `frontend/src/api/{types,endpoints}.ts`, `frontend/src/styles/studio/tools.css`, `doc/api.md`, `doc/architecture.md`, `doc/environment-variables.md`, `CLAUDE.md`
- **Verification:** `npm run lint` clean (Biome, Ruff, mypy, import-linter, size); `npm run typecheck`; backend 150 tests (13 new, against an in-process FastMCP server through the real client) and frontend 83 tests (2 new) pass. Not tried against a real third-party MCP server.

## 2026-12-03 03:35 IST — Deploy: agent-as-tool
- **Type:** deploy
- **Summary:** `npm run deploy` rebuilt api and web (db unchanged; no migration needed, `config` already existed).
- **Files:** (none)
- **Verification:** `/api/health` returned `{"ok":true,"db":true}`.

---

## 2026-12-03 03:20 IST — Agent-as-tool
- **Type:** feature
- **Summary:** New tool kind `agent`: a tool that hands a task to another of the user's agents and returns
  its reply. The target runs once on its own provider/model/prompt with no tools (no chaining), reply capped
  at 2,048 tokens / 8,000 chars; failures return as error results. Target must be owned by the user. UI: "Another
  agent" in the New tool chooser; the knowledge editor became `SimpleToolEditor` shared by both kinds.
- **Files:** backend/app/tools/agent_tool.py, services/sub_agent.py, services/tool_runtime.py,
  services/custom_tools.py, schemas.py, presenters.py, deps.py, tests/test_agent_tools.py,
  frontend pages/studio/{SimpleToolEditor,ToolEditorPage,ToolsPage}.tsx, doc/*
- **Verification:** pytest 137 passed, vitest 81 passed, lint (biome, ruff, mypy, import-linter) clean.

---

## 2026-12-03 02:45 IST — Deploy: knowledge base tools
- **Type:** deploy
- **Summary:** `npm run deploy` rebuilt the db (pgvector image), api and web images. The data volume was kept;
  migration 0006 applied on api boot.
- **Files:** (none)
- **Verification:** `/api/health` returned `{"ok":true,"db":true}`; `pg_extension` lists `vector`;
  `alembic_version` is `0006_add_knowledge_tools`. Live indexing with a real `OPENAI_API_KEY` was not exercised
  (no key on this machine).

---

## 2026-12-03 02:30 IST — Tool kinds and knowledge base tools
- **Type:** feature
- **Summary:** Tools now have a `kind`. New `knowledge` kind: users upload PDF, Word, TXT/Markdown
  files or add allowlisted https pages; documents are chunked, embedded (OpenAI
  `text-embedding-3-small`) into pgvector and searched by a per-tool search tool during live runs
  (top 5 passages). Indexing runs in an in-process worker; interrupted documents are marked failed on
  startup and can be re-indexed. Without `OPENAI_API_KEY` uploads return 503 `KNOWLEDGE_DISABLED` and
  knowledge tools are omitted from runs. The db image is now built from `docker/Dockerfile.db`
  (Alpine + vendored pgvector 0.8.1). UI: kind chooser on New tool, knowledge editor with documents
  panel (upload, URL, status, re-index, delete, polling). A tool's kind cannot change.
- **Files:** backend/alembic/versions/0006_add_knowledge_tools.py, backend/app/knowledge/,
  services/knowledge*.py, services/tool_runtime.py, routes/knowledge.py, tools/knowledge.py, llm.py,
  deps.py, docker/Dockerfile.db, compose.yaml, ci.yml, deploy.sh, nginx.conf,
  frontend pages/studio/{ToolEditorPage,HttpToolEditor,KnowledgeToolEditor}.tsx,
  components/tools/KnowledgeDocuments.tsx, doc/*, CLAUDE.md
- **Verification:** backend pytest 130 passed; vitest 80 passed; tsc, biome, ruff, mypy and
  import-linter clean (see deploy entry below for the deploy result).

---

## 2026-12-01 16:02 IST — Custom tools: any HTTP method, headers and JSON body
- **Type:** feature
- **Summary:** Custom tools can now call any method, not only GET. Each tool has a fixed `method`
  (GET, POST, PUT, PATCH, DELETE), `headers` (up to 20, stored with the tool) and a `body` JSON object
  (POST, PUT, PATCH only, 8 KB cap). A body value that is exactly `{input_name}` is replaced by the
  model's typed input. Inputs used in the path or body are required; other inputs are query
  parameters. Header names that would break the request (Host, Content-Length, Transfer-Encoding and
  similar) are refused. Per the user's choices: configured per API, values stored in the tool, and
  writes need no per-call approval (allowlist only). The built-in `http_request` tool stays GET only.
  The allowlist, https-only and no-redirect rules still apply to every method.
- **Security note:** header values, including API keys, are stored as plain text in
  `custom_tools.headers`. Anyone with database access can read them. Server environment variables
  were the recommended alternative and were not chosen.
- **Files:** `backend/app/tools/custom_http.py` (request builder and validation),
  `backend/app/tools/http_request.py` (`fetch` takes method, headers, body),
  `backend/app/models.py`, `backend/alembic/versions/0005_add_custom_tool_requests.py`,
  `backend/app/schemas.py`, `backend/app/services/custom_tools.py`, `backend/app/presenters.py`,
  `frontend/src/components/tools/ToolRequestEditor.tsx`, `frontend/src/lib/toolRequest.ts`,
  `frontend/src/pages/studio/ToolEditorPage.tsx`, `frontend/src/api/types.ts`, `doc/api.md`.
- **Verification:** `npm run lint` (Biome, Ruff, mypy, import-linter, 600-line check) passed;
  `npm run typecheck` passed; `npm test` passed (web 74, API 110, including 7 new request tests
  for POST body and query placement, DELETE with a stored header, a refused host making no request,
  and validation of GET bodies, forbidden headers and unknown body placeholders); `npm run build`
  passed. `npm run deploy` rebuilt `web` and `api`; migration 0005 applied on boot; `/api/health`
  returned 200 with `db: true`. The live provider path with a non-GET tool was not run (no provider
  key or allowlisted host on this machine).

## 2026-12-01 16:00 IST — Tools library: create and edit custom HTTP tools
- **Type:** feature
- **Summary:** New **Tools** page in Studio (sidebar, list and editor) for user-defined HTTP GET tools:
  name, description, URL template with `{input}` placeholders, and typed inputs. Built-in tools are
  listed read-only. Agents reference a custom tool as `custom:<id>` and pick it in the same Tools
  checklist as built-ins. Saving an agent checks that every custom reference belongs to the user. At
  run time the tool is offered only if `TOOL_HTTP_ALLOWED_HOSTS` is set; each call goes through the
  same https, allowlist, redirect and size rules as `http_request`. Editing uses the same versioned
  PATCH and 409 conflict as agents.
- **Files:** `backend/app/models.py` (CustomTool), `backend/alembic/versions/0004_add_custom_tools.py`,
  `backend/app/repositories/custom_tools.py`, `backend/app/services/custom_tools.py`,
  `backend/app/tools/custom_http.py`, `backend/app/tools/registry.py`, `backend/app/tools/http_request.py`
  (helpers made public), `backend/app/routes/tools.py`, `backend/app/schemas.py`,
  `backend/app/presenters.py`, `backend/app/services/agents.py`, `backend/app/services/live_runs.py`,
  `backend/app/deps.py`, `backend/app/main.py`, `backend/tests/test_custom_tools.py` (new),
  `backend/tests/test_live_run_tools.py`, `frontend/src/pages/studio/ToolsPage.tsx`,
  `frontend/src/pages/studio/ToolEditorPage.tsx`, `frontend/src/components/tools/ToolParamsEditor.tsx`,
  `frontend/src/components/agents/AgentToolPicker.tsx`, `frontend/src/pages/studio/AgentEditorPage.tsx`,
  `frontend/src/router.tsx`, `frontend/src/pages/studio/StudioLayout.tsx`,
  `frontend/src/styles/studio/tools.css`, `frontend/src/api/{endpoints,types}.ts`,
  `frontend/src/lib/tools.ts`, `doc/api.md`, `doc/testing.md`.
- **Verification:** `npm run lint`, `npm test` (65 web, 102 API), `npm run typecheck`, `npm run build`
  all passed.

## 2026-12-01 16:10 IST — Deploy: Tools library
- **Type:** deploy
- **Summary:** `npm run deploy` after the Tools library change. The API and web containers were recreated;
  the API ran migration `0004_add_custom_tools` on boot and came up healthy.
- **Verification:** `GET http://localhost:8080/api/health` returned 200; unauthenticated `GET /api/tools`
  returned 401; signed-in create and list smoke-tested against the running stack.

## 2026-12-01 16:30 IST — Style: tool input rows use the shared input styles
- **Type:** style
- **Summary:** The input name, description and type controls in the tool editor had no `input` class, so
  they rendered with browser-default styling. They now use the shared `.input` styles. Deployed.
- **Files:** `frontend/src/components/tools/ToolParamsEditor.tsx`.
- **Verification:** `npm run lint`, `npm test` (65 web), `npm run typecheck`, `npm run build` passed;
  `npm run deploy` succeeded; `/api/health` returned 200; the editor rendered with the styled inputs in the
  built-in browser.

## 2026-12-01 15:34 IST — Tool execution loop for live agent runs (http_request)
- **Type:** feature
- **Summary:** Live runs can now execute server-side tools. An agent's saved `tools` are offered to the
  model; when the model calls one, the server runs it, returns the result, and streams another round,
  for at most 5 tool rounds. The first tool is `http_request` (GET only, https only, host must be in
  `TOOL_HTTP_ALLOWED_HOSTS`, no redirects, 10 s timeout, 8 KB body cap). With no allowed hosts the
  tool is not offered. Conversation turns are provider-neutral (`UserTurn`, `AssistantTurn`,
  `ToolResultsTurn`); the Anthropic and OpenAI-compatible adapters convert them to their wire formats,
  so SDKs stay in `app/llm.py`. New SSE frames `tool:start` and `tool:end` (summary only, never the
  body). Hitting the round limit ends the run with `TOOL_LOOP_LIMIT`. The run panel lists tool calls
  and their outcome. Usage is now reported cumulatively across rounds. Own loop on the official SDKs;
  LangGraph deferred until durable runs or approvals are needed.
- **Files:** `backend/app/tools/` (registry, http_request), `backend/app/llm.py`,
  `backend/app/services/live_runs.py`, `backend/app/routes/agents.py`, `backend/app/deps.py`,
  `backend/app/config.py`, `backend/requirements.txt` (httpx), `pyproject.toml` (import contract for
  `app.tools`), `frontend/src/components/agents/AgentRunPanel.tsx` (+ test),
  `frontend/src/styles/studio/agent-run.css`, `frontend/src/api/types.ts`,
  `backend/tests/test_live_run_tools.py` (new), `backend/tests/test_live_runs.py`,
  `backend/tests/test_llm_adapters.py`, `doc/api.md`, `doc/environment-variables.md`,
  `doc/architecture.md`, `doc/testing.md`, `CLAUDE.md`.
- **Verification:** `npm run lint` (Biome, Ruff, mypy, 7 import-linter contracts, 600-line check) passed;
  `npm test` passed (60 web, 94 API); `npm run typecheck` and `npm run build` passed. Not verified
  against a live provider: no provider key or allowlisted host was configured in this run.
- **Deploy:** `npm run deploy`. Rebuilt and recreated the web and API services; API healthy after
  migrations; `GET http://localhost:8080/api/health` returned 200.

## 2026-12-01 15:09 IST — Multi-provider live runs: Claude, DeepSeek, OpenAI, Gemini, Mistral
- **Type:** feature
- **Summary:** Each agent now has a `provider` and a `model`. The editor offers a provider selector
  and that provider's chat models; live runs stream from whichever provider the agent uses. Keys are
  per provider and server-only; a provider without a key shows as "no key on server" and its runs
  return `503 LIVE_RUN_DISABLED` naming the variable. Model lists come from each provider's live
  model endpoint (chat models only, cached about an hour, 5 s timeout, parallel), with a static
  fallback list when discovery is unavailable.
  - **Backend:** new `app/providers.py` (pure table: ids, transports, key settings, base URLs,
    max-tokens argument, usage streaming, fallback models); `app/llm.py` gains
    `OpenAICompatibleGateway` (one adapter for DeepSeek, OpenAI, Gemini, Mistral via the official
    `openai` SDK), `build_gateway`, `list_provider_models`; Anthropic keeps `AnthropicGateway`.
    New `app/catalog.py` (framework-free chat-model filters and TTL cache with injected clock) and
    `services/providers.py`. New `GET /api/providers` (`routes/providers.py`). `deps.get_gateway`
    selects the adapter by provider and caches one client per key. Config gains the four keys.
    `Agent.provider` (migration `0003_add_agent_provider`: adds the column, backfills by model
    prefix, CHECK on the five ids). Create infers provider from the model when omitted. Live-model
    gate (`MODEL_NOT_LIVE`) removed; any configured provider runs. Start SSE frame includes
    `provider`. Import-linter: catalog and discovery stay framework-free; only `app.llm` imports
    provider SDKs.
  - **Frontend:** `api/types.ts` provider types and `providers.list` endpoint; `frontend/shared/constants.ts`
    provider labels and fallback list (replaces the Claude-only model constants); `AgentEditorPage`
    loads `/providers` with fallbacks, provider and model selects, and switches the model to the
    provider default; `AgentRunPanel` gates Run on whether the saved agent's provider is configured;
    `AgentsPage` badge shows provider and model; copy on overview and auth intro de-Claude-ified.
  - **Docs:** `doc/{api,architecture,deployment,environment-variables,run-locally,testing}.md` and
    `CLAUDE.md` describe the five provider keys, the transports and discovery.
  - **Limitation:** once keys are set, any signed-in user can run any chat model on the server key;
    the rate limiter covers auth routes only. Revisit before a multi-user deployment.
- **Files:** `backend/app/{providers.py,catalog.py,llm.py,deps.py,config.py,models.py,schemas.py,presenters.py}`,
  `backend/app/services/{providers.py,agents.py,live_runs.py}`, `backend/app/routes/{providers.py,agents.py}`,
  `backend/app/main.py`, `backend/alembic/versions/0003_add_agent_provider.py`,
  `backend/tests/{test_llm_adapters.py,test_providers.py,test_live_runs.py,test_agents.py,conftest.py}`,
  `backend/requirements.txt` (`openai>=3,<4`), `pyproject.toml`, `compose.yaml`,
  `frontend/shared/constants.ts`, `frontend/src/api/{types.ts,endpoints.ts,client.test.ts}`,
  `frontend/src/components/agents/AgentRunPanel.{tsx,test.tsx}`,
  `frontend/src/pages/studio/{AgentEditorPage.tsx,AgentEditorPage.test.tsx,AgentsPage.tsx,OverviewPage.tsx}`,
  `frontend/src/components/auth/StudioIntro.tsx`, `frontend/src/workflow/{graph,simulate}.test.ts`,
  `doc/*`, `CLAUDE.md`
- **Verification:** `npm run lint` passed (Biome, Ruff, mypy, six import contracts, 600-line check);
  `npm test` passed (84 API tests; web suite passed in the same run); `npm run typecheck` clean;
  `npm run build` succeeded earlier in the session. Live calls to DeepSeek, OpenAI, Gemini and
  Mistral were **not** exercised: no keys in this environment. Adapter behaviour is covered by fake
  clients only.
- **Deploy:** `npm run deploy` rebuilt the API and web images; `rand_app_api` and `rand_app_web`
  recreated. `/api/health` → 200. Migration `0003_add_agent_provider` applied on the dev database
  (`alembic_version` = `0003_add_agent_provider`); existing agents backfilled (`anthropic` × 1 on
  the dev DB). Image has `openai 3.61.0` and `anthropic 1.17.0`. `GET /api/providers` without a
  session → 401 (route is mounted). Authenticated checks (provider list with no keys, `503` naming
  the variable) were not run, to avoid creating a test account on the dev database.

## 2026-12-01 14:22 IST — Multi-provider plan added to the repo
- **Type:** docs
- **Summary:** Copied the approved multi-provider live-run plan into the repository as
  `plan.md` for reference (Claude, DeepSeek, OpenAI, Gemini, Mistral; two transports, per-provider
  keys, model discovery, `agents.provider` migration). Implementation has not started; the plan
  is paused after the user stopped the dependency install.
- **Files:** `plan.md`
- **Verification:** Documentation only; no build, test or deploy.

## 2026-12-01 13:05 IST — Live agent test runs: real Claude streaming over SSE
- **Type:** feature
- **Summary:** The agent editor now runs the saved agent against Claude and streams the reply
  token-by-token. Runs are ephemeral (nothing persisted) and limited to the three real Claude
  models; other models stay simulation-only. Tools remain metadata and are not executed.
  - **Backend:** new `app/llm.py` (the only module importing `anthropic`; `LIVE_MODELS`,
    domain events, `AnthropicGateway` using `client.messages.stream`, SDK error → safe
    `ModelError`). New `services/live_runs.py` (ownership via the agents service, live-model gate,
    start/delta/usage/done events, refusal and `max_tokens` handling). New
    `POST /api/agents/{id}/run` in `routes/agents.py` returning SSE with
    `X-Accel-Buffering: no`; errors before the stream use the JSON envelope, failures after it
    arrive in `done`. `deps.get_live_target` uses `Depends(get_db, scope="function")` so the DB
    session closes before streaming; `get_gateway` returns 503 `LIVE_RUN_DISABLED` without a key.
    `AgentRunRequest` (prompt, 1–20,000 chars); `ANTHROPIC_API_KEY` added to settings; official
    SDK pinned `anthropic>=1.0,<2`. New import-linter contract keeps `app.llm` framework-free.
  - **Frontend:** `lib/sse.ts` incremental frame parser; `api.stream` in the client (POST, abort,
    401 handling, `TextDecoder(stream: true)`); `agents.run` endpoint; new
    `AgentRunPanel.tsx` below the agent form (prompt, Run/Stop, streaming transcript, usage,
    truncation/refusal notes, disabled reasons for unsaved/dirty/non-Claude); `isLiveModel` in
    shared constants; temperature hint now says current Claude models don't accept it. Copy
    updates on the overview and auth intro.
  - **Ops:** Compose passes `ANTHROPIC_API_KEY: ${ANTHROPIC_API_KEY:-}` from the repo `.env`;
    nginx disables buffering and raises read/send timeouts for `/api/`.
- **Files:** `backend/app/{llm.py,services/live_runs.py,deps.py,routes/agents.py,schemas.py,config.py}`,
  `backend/requirements.txt`, `backend/tests/{test_live_runs.py,conftest.py}`, `pyproject.toml`,
  `compose.yaml`, `docker/nginx.conf`, `frontend/src/lib/{sse.ts,sse.test.ts}`,
  `frontend/src/api/{client.ts,client.test.ts,endpoints.ts,types.ts}`,
  `frontend/src/components/agents/{AgentRunPanel.tsx,AgentRunPanel.test.tsx}`,
  `frontend/src/pages/studio/{AgentEditorPage.tsx,OverviewPage.tsx}`,
  `frontend/src/styles/studio/agent-run.css`, `frontend/src/styles/studio.css`,
  `frontend/shared/constants.ts`, `frontend/src/components/auth/StudioIntro.tsx`,
  `doc/{api,architecture,deployment,environment-variables,run-locally,testing}.md`, `CLAUDE.md`
- **Verification:** `npm run lint` clean (59 Biome files, Ruff, mypy 33 files, 4 import contracts,
  600-line check); **54 web + 52 API tests** pass (new coverage: SSE framing across chunk
  boundaries, streaming client, panel states, 10 API live-run cases with a fake gateway);
  typecheck and build clean; `npm run deploy` rebuilt **api and web** (nginx + Compose changed);
  `nginx -t` OK; API image has `anthropic 1.17.0`; health 200. Through nginx: Claude agent with no
  key → `503 LIVE_RUN_DISABLED`, `gpt-4o` agent → `400 MODEL_NOT_LIVE`. Headless Chrome: signed in
  with `dev@example.com`, ran the panel, saw the Failed badge and the 503 alert; switching the
  model marks the form dirty and disables Run. OpenAPI now documents the route's
  `text/event-stream` response; an api-only redeploy applied that annotation and health stayed
  200. Real-token streaming needs a key in `.env` (documented); the contract is covered by the
  fake-gateway tests.

## 2026-11-27 21:37 IST — Login page presents the AI Studio and gains an intro panel
- **Type:** feature / style
- **Summary:** The auth pages now say what the product is and sell it in the design system's
  voice.
  - **Header lockup:** the Strataix wordmark gains a mono divider and an "AI Studio" label, so
    every auth page names the product.
  - **Intro panel** (`components/auth/StudioIntro.tsx`): two-column auth layout from 900px —
    eyebrow "Strataix AI Studio", headline "Build agents. Wire them into workflows.", a lede, a
    miniature Start → Agent → Output graph echoing the canvas, three numbered feature rows
    (Agents, Workflows, Runs), and a live-dot note "Simulated runtime — no model calls are made."
  - **Layout:** `AuthShell` wraps the card in a new `.auth__body` grid; `StudioIntro` sits beside
    it on wide screens and is hidden below 900px, where the card copy still names the studio.
    Copy changes: "Sign in to your Strataix AI Studio workspace." and "Set up your Strataix AI
    Studio workspace."
  - **CSS:** new `styles/auth-intro.css` (imported in `main.tsx`) so `login.css` stays under 600
    lines. All colors use `--sx-*` tokens, so light and dark both work.
  - **Fix:** once the card moved into a nested grid its `calc(100% - 40px)` width no longer
    resolved on narrow screens; changed to `min(420px, 100%)` with an explicit
    `grid-template-columns` on the body.
- **Files:** `frontend/src/components/auth/StudioIntro.tsx` (new),
  `frontend/src/components/auth/AuthShell.tsx`, `frontend/src/styles/auth-intro.css` (new),
  `frontend/src/styles/login.css`, `frontend/src/main.tsx`, `frontend/src/pages/LoginPage.tsx`,
  `frontend/src/pages/SignupPage.tsx`, `frontend/src/pages/LoginPage.test.tsx`
- **Verification:** `npm run lint` clean (54 files, 3 import contracts, size check); **38 web
  tests** pass (new test asserts the studio intro and card copy); typecheck and build clean;
  web-only deploy; health 200. Screenshots: desktop dark and light, 1440px; signup; and an
  emulated 390×844 viewport via CDP confirming `scrollWidth == innerWidth` (390), card 334px and
  `aside` hidden.

## 2026-11-27 21:34 IST — Temporary accounts removed from the dev database
- **Type:** chore
- **Summary:** Deleted the 19 throwaway accounts created by earlier verification runs (`ada+`,
  `docker+`, `form+`, `lint+`, `studio+`, `verify+` at `example.com`) and their cascaded data.
  Kept a single known dev login, `dev@example.com` (created in the previous step), which owns the
  auto-created starter workflow. Pre-cleanup dump saved to `/tmp/rand_app_pre_cleanup.sql`.
  No source, schema, or container changes — this is database state only.
- **Files:** none (database rows in `users`, `agents`, `workflows`, `workflow_runs`, `sessions`)
- **Verification:** `DELETE 19` committed; users 20 → 1, agents 15 → 0, workflows 11 → 1, runs 9 →
  0, sessions 12 → 3; the remaining workflow's `user_id` belongs to `dev@example.com`; login
  re-tested with 200.

## 2026-11-27 21:29 IST — Ignore Python tool caches
- **Type:** config
- **Summary:** `.mypy_cache/`, `.ruff_cache/` and `.import_linter_cache/` were generated at the
  repo root but missing from `.gitignore`, so they would have been committed once the directory
  became a git repository. Added them under a new "Python tool caches" section. Existing entries
  (`.venv/`, `.deploy/`, `__pycache__/`, `.pytest_cache/`) were already correct.
- **Files:** `.gitignore`
- **Verification:** Patterns tested in a throwaway git repo seeded with every ignored path plus a
  control file: `git status --porcelain` listed only `.gitignore` and the control file, and
  `git check-ignore -q` confirmed all three new cache dirs are ignored. No rebuild or deploy
  needed (repo metadata only).

## 2026-11-27 21:27 IST — Repository split into frontend/ and backend/
- **Type:** refactor
- **Summary:** Moved the React/Vite app into `frontend/` (`src/`, `public/`, `shared/`,
  `index.html`, Vite/TS/Biome configs, package files, `node_modules`) and renamed `api/` to
  `backend/`. Root `package.json` is now a dependency-free orchestrator (`npm test`, `lint`,
  `deploy`, `dev`, etc. proxy to `frontend/` and `.venv`); the frontend has its own package and
  scripts. Updated Dockerfiles (COPY paths), deploy change-detection paths, file-size roots,
  CI working paths, Ruff/mypy/import-linter paths, Alembic `%(here)s` paths (so `-c
  backend/alembic.ini` works from the root), and glob-based `.dockerignore`. Docs updated.
- **Files:** `frontend/**` (moved), `backend/**` (renamed), `package.json`, `frontend/package.json`,
  `docker/Dockerfile.api`, `docker/Dockerfile.web`, `scripts/deploy.sh`,
  `scripts/check-file-size.sh`, `.github/workflows/ci.yml`, `pyproject.toml`,
  `backend/alembic.ini`, `.dockerignore`, `CLAUDE.md`, `doc/**`
- **Verification:** `npm run lint` clean (Biome, Ruff, mypy, 3 import contracts, size check);
  37 web + 42 API tests pass; frontend build clean; both images rebuilt and deployed; health 200;
  signup form, studio mock run, session reload, logout and dialogs verified in the browser.

## 2026-11-27 21:24 IST — Top five quality rules implemented
- **Type:** refactor / feature
- **Summary:**
  1. **Transactions:** repositories now only `flush`; every mutating service commits once through
     `services/common.transaction()`, which rolls back the whole use case on any exception
     (signup, login rotation, logout, CRUD, run creation).
  2. **Pagination:** agents/workflows/runs lists take `limit` + opaque `(timestamp,id)` cursors and
     return `nextCursor`; invalid cursors → 400 `INVALID_CURSOR`. Agents/workflows pages gained a
     "Load more" control.
  3. **Optimistic concurrency:** Alembic `0002_add_version` adds `version` to agents/workflows;
     PATCH requires it, stale → 409 `VERSION_CONFLICT`; editors send the version and show a
     Reload action on conflict.
  4. **Global 401:** the API client notifies AuthProvider for protected 401s (excluding
     login/signup/me), which clears the user so the route guard redirects to login.
  5. **Import boundaries:** import-linter contracts enforce routes → services → repositories and
     forbid FastAPI/Starlette in services; split `errors` into pure `errors.py` + `error_handlers.py`
     and moved cookie helpers to `cookies.py` to remove transitive leaks.
- **Files:** `api/app/{services,repositories}/**`, `api/app/pagination.py`, `api/app/models.py`,
  `api/app/schemas.py`, `api/app/presenters.py`, `api/app/{errors,error_handlers,cookies}.py`,
  `api/app/routes/**`, `api/alembic/versions/0002_add_version.py`, `api/tests/**`,
  `src/api/{client,endpoints,types}.ts`, `src/pages/studio/**`, `src/styles/studio/layout.css`,
  `pyproject.toml`, `api/requirements-dev.txt`, `package.json`, `.github/workflows/ci.yml`,
  `doc/{api,architecture,coding-standards,testing}.md`, `CLAUDE.md`
- **Verification:** `npm run lint` clean (Biome, Ruff, mypy 31 files, 3 import contracts, 600-line
  check); **37 web + 42 API tests** pass; typecheck and build clean; both images rebuilt/deployed;
  migration `0002_add_version` applied; health 200; signup form, versioned workflow save + mock run,
  reload, logout and dialogs verified in the browser.

## 2026-11-27 21:16 IST — Coding standards: layering, shared API paths, reusable UI, 600-line limit
- **Type:** refactor / docs
- **Summary:**
  - Added `doc/coding-standards.md` and a mandatory summary in `CLAUDE.md`, including the rule
    that nothing is committed/pushed/branched/PR'd unless explicitly requested.
  - **API URLs:** all frontend paths now live in `src/api/endpoints.ts`; `client.ts` owns
    `API_BASE`; no page/component contains a URL literal.
  - **Reuse:** extracted `TextField` + `PasswordReveal` (`src/components/ui/TextField.tsx`) and
    refactored the login and signup forms to use them.
  - **File limit:** split the 1,501-line `studio.css` into five files under 600 lines
    (`src/styles/studio/*.css`) imported in the original cascade order.
  - **Backend layering:** thin routes → `services/` (business rules, ownership, size limits) →
    `repositories/` (SQLAlchemy only) → models; added `presenters.py` for ORM→DTO mapping.
    `security.py` now holds primitives only; `deps.py` resolves sessions through the repository.
  - **Enforcement:** `scripts/check-file-size.sh` fails above 600 lines; wired into
    `npm run lint` and the CI web job.
- **Files:** `doc/coding-standards.md`, `doc/README.md`, `doc/architecture.md`, `doc/testing.md`,
  `CLAUDE.md`, `src/api/endpoints.ts`, `src/api/client.ts`, `src/components/ui/TextField.tsx`,
  `src/pages/LoginPage.tsx`, `src/pages/SignupPage.tsx`, studio pages, `src/styles/studio.css`
  and `src/styles/studio/*.css`, `api/app/{routes,services,repositories,presenters,deps,security}.py`,
  `scripts/check-file-size.sh`, `package.json`, `.github/workflows/ci.yml`
- **Verification:** `npm run lint` clean (Biome, Ruff, Ruff-format, mypy 28 files, size check);
  34 web + 36 API tests pass; typecheck and build clean; both images rebuilt and deployed; health
  200; signup form, studio canvas/run, and dialog flows verified; workflow editor screenshot
  confirms the split CSS preserves styling.

## 2026-11-27 21:08 IST — Linting, formatting, type checking and CI
- **Type:** chore (tooling)
- **Summary:** Added quality gates:
  - **Web:** Biome 2.6 (lint + format) — ESLint was not usable because typescript-eslint's
    peer range excludes TypeScript 7. Config in `biome.json`; 30 files formatted; lint fixes:
    ARIA roles on skeletons, removed `autoFocus`, replaced non-null assertions, corrected a hook
    dependency array, stable keys for log/issues, and rebuilt the modal backdrop as an accessible
    dismiss button.
  - **API:** Ruff 0.17 (lint + format) and mypy 1.20 via `pyproject.toml`; 9 files reformatted;
    `raise … from None` in exception handlers; stricter typing (middleware signatures, UUID
    parameter, optional update fields). Mypy caught an invalid response union on `/api/health`,
    fixed with `response_model=None`.
  - **Scripts:** `npm run lint`, `lint:web`, `lint:py`, `lint:fix`, `format`, `format:check`.
  - **CI:** `.github/workflows/ci.yml` with web (Biome, typecheck, Vitest, build), API (Ruff,
    mypy, pytest against a Postgres 17 service) and Docker image build jobs.
- **Files:** `biome.json`, `pyproject.toml`, `.github/workflows/ci.yml`, `package.json`,
  `api/requirements-dev.txt`, `src/**`, `api/**`, `src/styles/studio.css`, `doc/testing.md`,
  `doc/run-locally.md`, `doc/deployment.md`, `CLAUDE.md`
- **Verification:** `npm run lint` clean (Biome, Ruff, Ruff-format, mypy 15 files); 34 web + 36
  API tests pass; typecheck and production build clean; both images rebuilt and deployed; health
  200; modal open/cancel/backdrop verified in the browser.
- **Note:** the directory is not a git repository yet, so CI will only run once it is initialised
  and pushed to GitHub.

## 2026-11-27 21:02 IST — Documentation suite, journal, and journaling policy
- **Type:** docs
- **Summary:** Added a `doc/` folder with architecture, local-run, deployment, environment
  variable, API, and testing guides plus an index. Created this root `journal.md` and added a
  mandatory journaling rule to `CLAUDE.md` (log every change, however small). Moved the project
  instructions from `.claude/CLAUDE.md` to the root in the preceding step.
- **Files:** `doc/README.md`, `doc/architecture.md`, `doc/run-locally.md`, `doc/deployment.md`,
  `doc/environment-variables.md`, `doc/api.md`, `doc/testing.md`, `journal.md`, `CLAUDE.md`
- **Verification:** Documentation-only change; no image rebuild or deploy required.

## 2026-11-27 20:56 IST — Swagger/OpenAPI enabled
- **Type:** feature
- **Summary:** Re-enabled FastAPI documentation at `/api/docs`, `/api/redoc`, and
  `/api/openapi.json` behind an `ENABLE_DOCS` setting (default true). It had been disabled during
  the Python port for parity with the old API.
- **Files:** `api/app/config.py`, `api/app/main.py`, `api/tests/test_security_compat.py`
- **Verification:** 36 pytest passing; API-only deploy; `/api/docs` 200 and schema lists 10 paths.

## 2026-11-27 20:50 IST — Backend rewritten from Node/Fastify to Python/FastAPI
- **Type:** refactor
- **Summary:** Replaced the TypeScript API with FastAPI + Pydantic v2 + sync SQLAlchemy 2 +
  psycopg 3 + Alembic. Preserved the API contract (routes, camelCase JSON, error envelope,
  cookie name/flags), password hash format, and session token hashing so existing accounts,
  sessions, and data keep working. Alembic baseline is idempotent and adopted the existing DB.
  Updated the API Dockerfile, Compose healthcheck, deploy paths, and scripts.
- **Files:** `api/` (new), `docker/Dockerfile.api`, `compose.yaml`, `scripts/deploy.sh`,
  `package.json`, `.gitignore`, `.dockerignore`, `CLAUDE.md`
- **Verification:** 36 pytest incl. scrypt/session compatibility; existing account login; full
  browser flow (signup → agent → canvas → mock run → logout); data counts preserved.

## 2026-11-27 20:45 IST — Node backend removed
- **Type:** chore
- **Summary:** Deleted the old `server/` directory and pruned Node backend dependencies
  (Fastify, pg, zod, dotenv, tsx, concurrently) and their scripts. Pointed typecheck, tests,
  and deploy detection at the Python API.
- **Files:** `server/` (removed), `package.json`, `package-lock.json`, `scripts/deploy.sh`
- **Verification:** 34 web tests, typecheck and build clean; deploy reported web-only change.

## 2026-11-27 20:41 IST — Migrated the runtime to Docker Desktop with data preserved
- **Type:** config
- **Summary:** The containers were running under Colima while Docker Desktop (a separate engine)
  showed nothing. Dumped Postgres, stopped the Colima stack, switched the Docker context to
  `desktop-linux`, created the new volume, restored the dump, and rebuilt the images there.
  Updated the deploy script to target the Docker Desktop socket with a credential-free config.
- **Files:** `scripts/deploy.sh`, `CLAUDE.md`
- **Verification:** Containers visible in Docker Desktop; 5 users restored; full UI flow passed.

## 2026-11-27 20:30 IST — Full stack containerized with targeted deploys
- **Type:** feature
- **Summary:** Added nginx and API Dockerfiles and Compose services (web/api/db), nginx proxying
  `/api` same-origin, API healthcheck, and a deploy script that rebuilds only the changed service
  using mtime markers. Fixed the API bind address so nginx could reach it.
- **Files:** `compose.yaml`, `docker/Dockerfile.api`, `docker/Dockerfile.web`, `docker/nginx.conf`,
  `scripts/deploy.sh`, `package.json`, `.dockerignore`
- **Verification:** Health 200 through nginx; signup → studio → run → logout in the containers;
  change detection verified for web-only and api-only edits.

## 2026-11-27 19:50 IST — AI studio: auth, agents, workflows, mock runs
- **Type:** feature
- **Summary:** Built real accounts and sessions, the studio shell, agent CRUD, a React Flow
  workflow canvas with Start/Agent/Tool/Condition/Output nodes, graph validation, a simulated run
  engine with cancellation and streaming logs, and persisted run history. Added API and frontend
  tests throughout.
- **Files:** `src/pages/`, `src/components/workflow/`, `src/workflow/`, `src/auth/`,
  `src/api/`, backend routes and schemas (Node at the time), tests
- **Verification:** API and frontend suites green; full browser walkthrough.

## 2026-11-27 19:30 IST — Strataix login page
- **Type:** feature
- **Summary:** Created the React + Vite login page using Strataix tokens pulled from the live
  design system stylesheet, brand assets, dark/light themes, validation, and accessibility.
- **Files:** `src/`, `public/brand/`, `src/styles/`, `index.html`, project config
- **Verification:** 8 initial tests passed; screenshots in both themes.
