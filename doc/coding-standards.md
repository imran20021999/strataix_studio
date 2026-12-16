# Coding standards

These rules apply to all code in this repository. They are enforced by `npm run lint`
(Biome, Ruff, mypy), `scripts/check-file-size.sh`, CI, and review. When in doubt, prefer the
simplest solution that keeps each piece doing one job.

## Naming

- **TypeScript/React:** `camelCase` for variables/functions, `PascalCase` for components/types,
  `SCREAMING_SNAKE_CASE` for module constants. Files: `PascalCase.tsx` for components,
  `camelCase.ts` for modules. Booleans read as questions (`isLoading`, `canSave`).
- **Python:** `snake_case` for functions/variables/modules, `PascalCase` for classes,
  `UPPER_SNAKE_CASE` for constants. Pydantic field names are snake_case with camelCase aliases
  for the wire format.
- Names describe intent, not implementation (`outstandingInvoices`, not `list2`). No
  abbreviations except established ones (`id`, `db`, `api`).

## Reuse

- Look for an existing function/component before writing a new one.
- Shared UI primitives live in `frontend/src/components/ui/` (buttons via CSS classes, `PageHeader`,
  `EmptyState`, `Modal`, form fields, icons). Pages compose them; they do not re-implement them.
- Shared helpers live in `frontend/src/lib/`, `frontend/src/workflow/`, or `frontend/shared/` (types/constants).
- On the server, shared logic belongs in `services/` or `repositories/`, never copy-pasted
  between routes.

## API calls (frontend)

- **All HTTP goes through `frontend/src/api/client.ts`.** Components never call `fetch` directly.
- **All endpoint paths live in `frontend/src/api/endpoints.ts`.** No URL string literals in pages or
  components; import `endpoints` (and `API_BASE` only inside the client).
- New endpoints get one entry in `endpoints.ts` and are reused everywhere.

```ts
// frontend/src/api/endpoints.ts
export const API_BASE = '/api'
export const endpoints = {
  agents: { list: '/agents', detail: (id: string) => `/agents/${id}` },
}
```

## Backend layering (routes → services → repositories)

Each layer has exactly one responsibility. Do not skip layers.

| Layer | Location | Responsibility | Must not |
|---|---|---|---|
| Routes | `backend/app/routes/` | HTTP concerns: dependencies, status codes, cookies, response envelope | Contain SQLAlchemy queries or business rules |
| Services | `backend/app/services/` | Business rules: ownership (404), validation rules, size limits, auth flows, transactions | Import FastAPI request/response objects or return HTTP responses |
| Repositories | `backend/app/repositories/` | SQLAlchemy queries and persistence only | Raise HTTP errors or contain business decisions |
| Models / schemas | `backend/app/models.py`, `schemas.py` | Tables and wire validation | Contain queries or side effects |
| Presenters | `backend/app/presenters.py` | ORM → response DTO mapping | Query the database |

Rules:
- A route should read like: parse input → call one service function → return a presenter DTO.
- Ownership checks (`WHERE user_id = …`) live in repositories (scoping) and services
  (turning a missing row into a 404). Cross-user access is always 404.
- **Transactions:** repositories never commit — they `flush`; services perform exactly one
  `commit()` per mutating use case through `services/common.transaction()`.
- **Pagination:** every list endpoint is paginated (`limit` + cursor, default capped); no
  unbounded `SELECT`s and no list response without `nextCursor`.
- **Concurrency:** mutable aggregates (agents, workflows) carry a `version`; PATCH requires the
  version the client read and a stale value returns `409 VERSION_CONFLICT`.
- Boundaries are enforced by `import-linter`: routes → services → repositories, and services
  must not import FastAPI/Starlette.
- Security primitives (`security.py`) are used by services, not routes.

## Frontend layering

- Pages (`frontend/src/pages/`) compose state and layout; presentational/reusable pieces go in
  `frontend/src/components/`.
- Domain logic (graph validation, mock execution, formatting) lives in `frontend/src/workflow/` and
  `frontend/src/lib/`, not inside components.
- Side effects (fetching) live in the API client or dedicated hooks; components stay readable.
- Session expiry is handled once: the API client notifies `AuthProvider` on protected 401s;
  pages must not implement their own logout-on-401 logic.

## File and function size

- **Maximum 600 lines per source file** (`.ts`, `.tsx`, `.py`, `.css`). Split by responsibility
  (e.g. CSS into `frontend/src/styles/studio/*.css` imported from `frontend/src/styles/studio.css`). Enforced by
  `scripts/check-file-size.sh` in `npm run lint` and CI.
- Functions should do **one job**. Aim for ≤ 40–50 lines; extract helpers instead of nesting.
- Components render; move data shaping, validation and side effects into helpers/hooks.

## Comments and docstrings

- Every Python module and every non-trivial function/class gets a one-line docstring or comment
  explaining *why* it exists, not what the syntax does.
- Comment non-obvious decisions (security, ordering, compatibility) briefly.
- No commented-out code, no stale TODOs. Explain invariants near the code they protect.
- Frontend: brief comments for non-obvious effects/edge cases; avoid narrating JSX.

## Types and correctness

- TypeScript `strict`; no `any`, no `@ts-ignore`/`@ts-expect-error` without a written reason.
- All Python function signatures are annotated; mypy must pass.
- No non-null assertions (`!`) in TypeScript — narrow with guards.
- Prefer exhaustive handling (`switch` with a default) over silent fallbacks.
- Validate at boundaries (Pydantic / API client), trust values inside.

## Errors and security

- Backend raises `ApiError` with the shared envelope; never leak SQL, stack traces or secrets.
- Do not swallow exceptions silently; log server errors, surface user-safe messages.
- Never weaken cookie/origin/rate-limit rules without a documented reason.
- Secrets never enter the repo or logs; use environment variables.

## Tests

- Add or update tests with every behaviour change. Cover failure paths.
- API tests hit a real Postgres test database; never point them at a development database.
- Run `npm test`, `npm run lint`, `npm run typecheck` before finishing a change.

## Git and commits

- **Never create a commit, push, branch, or open a PR unless the user explicitly asks.**
  The assistant may leave changes uncommitted indefinitely.
- When asked to commit: one logical change per commit, conventional message, no secrets, and
  reference the journal entry if useful.
- Never rewrite pushed history or force-push without explicit permission.

## Process

- Keep changes small and focused; do not refactor unrelated code in the same change.
- Update `doc/` when behaviour, setup, or the API changes.
- Log every change in `journal.md` before finishing (see `CLAUDE.md`).
