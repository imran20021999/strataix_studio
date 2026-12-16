# Multi-provider live runs (Claude, DeepSeek, OpenAI, Gemini, Mistral)

## Context

The studio's live agent runs are Claude-only: `backend/app/llm.py` holds one Anthropic gateway,
`LIVE_MODELS` is three Claude IDs, agents have no provider column, and the frontend hard-codes
six model IDs in `frontend/shared/constants.ts`. The user uses DeepSeek and wants to choose a
provider. Current DeepSeek models are `deepseek-flash` and `deepseek-v4-pro`; `deepseek-chat`
and `deepseek-reasoner` are retired, which is exactly why the model list must come from the
providers at runtime rather than from a hard-coded catalog.

Outcome: every live agent has a `provider`; the editor offers a provider selector and the
provider's real chat models; each provider has its own server-side key; DeepSeek, OpenAI, Gemini
and Mistral run through one OpenAI-compatible adapter while Anthropic keeps its own SDK adapter.

## Provider matrix

| Provider | id | Transport | Base URL | Key env | Fallback models |
|---|---|---|---|---|---|
| Anthropic | `anthropic` | `anthropic` SDK | SDK default | `ANTHROPIC_API_KEY` | claude-opus-5-5, claude-sonnet-5-5, claude-haiku-5-5 |
| DeepSeek | `deepseek` | OpenAI-compatible | `https://api.deepseek.com/v1` | `DEEPSEEK_API_KEY` | deepseek-flash, deepseek-v4-pro |
| OpenAI | `openai` | OpenAI-compatible | SDK default | `OPENAI_API_KEY` | gpt-5.4, gpt-5.4-mini, gpt-4o |
| Google Gemini | `google` | OpenAI-compatible | `https://generativelanguage.googleapis.com/v1beta/openai/` | `GEMINI_API_KEY` | gemini-2.5-pro, gemini-2.5-flash |
| Mistral | `mistral` | OpenAI-compatible | `https://api.mistral.ai/v1` | `MISTRAL_API_KEY` | mistral-large-latest, mistral-medium-latest, mistral-small-latest |

Fallback lists are only used when a key is absent or discovery fails; the live catalog is
authoritative. Provider order in the UI is the table order. New agents default to Anthropic /
`claude-sonnet-5-5` (user decision); all-chat-models display (user decision).

## Backend

### 1. Provider registry and adapters — `backend/app/llm.py`

- `ProviderSpec` dataclass: `id`, `label`, `transport` (`anthropic` | `openai`), `base_url`,
  `key_setting`, `fallback_models`, `default_model`, `max_tokens_field`
  (`max_tokens` | `max_completion_tokens`), `stream_usage` (bool).
- `PROVIDERS` tuple + `PROVIDER_BY_ID`; keep the existing `TextDelta` / `Usage` / `Completed`
  events, `ModelError` and `ModelGateway` protocol unchanged so `services/live_runs.py` needs
  only a provider field.
- Existing `AnthropicGateway` stays; gains no new behaviour.
- New `OpenAICompatibleGateway(api_key, base_url, max_tokens_field, stream_usage)` using the
  official `openai` SDK:
  - `client.chat.completions.create(model=…, messages=[system?, user], stream=True,
    max_tokens_field=…, stream_options={"include_usage": True} only when stream_usage)`.
  - Yield `TextDelta` for string `chunk.choices[0].delta.content`; ignore `reasoning_content`.
  - Capture final `finish_reason` and `usage` (prompt_tokens/completion_tokens) when present;
    never fail because usage is missing.
  - Map finish reasons to the existing vocabulary: `length` → `max_tokens`,
    `content_filter` → `refusal`, everything else → `end_turn`.
  - Map `openai.AuthenticationError` / `PermissionDeniedError` / `RateLimitError` /
    `BadRequestError` / `APIConnectionError` / `APIStatusError` to the same `ModelError` codes
    the Anthropic adapter uses (`MODEL_AUTH_FAILED`, `MODEL_RATE_LIMITED`, …).
- Per-provider param differences are flags, not code branches: OpenAI sends
  `max_completion_tokens`; the other four send `max_tokens`. Only OpenAI and DeepSeek request
  streamed usage; Gemini/Mistral omit `stream_options` to avoid strict-parameter rejections.
- Import-linter: extend the framework-free contract to `app.catalog`; `app.llm` remains the only
  module importing provider SDKs.

### 2. Model discovery — `backend/app/catalog.py` + `services/providers.py` + `routes/providers.py`

- `GET /api/providers` (authenticated) → 
  `{"providers":[{"id","label","configured","models":[{"id","label"}],"defaultModel"}]}`.
- Discovery per provider when its key is set: Anthropic `client.models.list()`, the others
  `OpenAI(base_url=…).models.list()`. Use 5 s timeout, zero retries, and run configured providers
  in parallel (`ThreadPoolExecutor`, max 5).
- Filters (chat models only):
  - Anthropic: ids starting `claude-`.
  - DeepSeek: ids starting `deepseek-`.
  - OpenAI: `gpt-*`, `o[0-9]*`, `chatgpt-*`; exclude `*audio*`, `*realtime*`, `*tts*`,
    `*transcribe*`, `*image*`, `*embedding*`, `*search*`, `dall-e*`, `whisper*`, `moderation*`,
    `sora*`.
  - Gemini: strip `models/`; include `gemini-*`; exclude `*embedding*`, `*image*`, `*tts*`,
    `*live*`, `*audio*`, `imagen*`, `veo*`, `aqa*`.
  - Mistral: include `mistral-*`, `magistral-*`, `codestral-*`, `ministral-*`, `devstral-*`,
    `open-mistral-*`; exclude `*embed*`, `*ocr*`, `*moderation*`, `voxtral*`.
- In-process TTL cache (~1 h) keyed by provider id, guarded by a lock; fallback list on missing
  key, exception, timeout or empty result. Log provider id only — never keys.
- Labels: Anthropic `display_name` when present; otherwise the model id.

### 3. Keys and gateway selection — `config.py`, `deps.py`

- Settings gain `deepseek_api_key`, `openai_api_key`, `gemini_api_key`, `mistral_api_key`
  (all `str | None = None`), alongside `anthropic_api_key`.
- `get_gateway(target=Depends(get_live_target), settings=Depends(get_settings))`: look up the
  spec by `target.provider`, read `getattr(settings, spec.key_setting)`, raise
  `503 LIVE_RUN_DISABLED` with the exact env var name when blank, and cache gateways per
  `(provider, key)` for connection reuse (lock-guarded; routes run in a threadpool).

### 4. Data model and migration

- `Agent` gains `provider: str` (`String(20)`, not null, default `anthropic`) in
  `backend/app/models.py`.
- New `backend/alembic/versions/0003_add_agent_provider.py` (down_revision `0002_add_version`),
  following the idempotent style:
  - `ADD COLUMN IF NOT EXISTS provider varchar(20) NOT NULL DEFAULT 'anthropic'`
  - backfill by model prefix where `provider = 'anthropic'`: `claude*` stays,
    `deepseek*` → deepseek, `gpt*`/`o[0-9]*` → openai, `gemini*` → google,
    `mistral*`/`magistral*`/`codestral*`/`ministral*`/`devstral*` → mistral.
  - `DROP CONSTRAINT IF EXISTS agents_provider_check`; add
    `CHECK (provider IN ('anthropic','deepseek','openai','google','mistral'))`.
  - Down: drop the constraint and column.

### 5. Schemas and live-run plumbing

- `ProviderId` literal in `schemas.py`; replace the six-value `ModelId` with
  `model: str` (1–80 chars, matching the DB column). Remove `MODELS`/`ModelId` duplication.
- `AgentCreate.provider` optional; when omitted, infer from the model prefix (same rules) so
  existing clients keep working. `AgentUpdate.provider` optional. `AgentOut` includes `provider`.
- `LiveRunTarget` gains `provider`; `RunStarted` and the SSE `start` frame include it.
- `prepare_live_run` no longer consults `LIVE_MODELS`: any supported provider is live; unknown
  providers are rejected by the schema, and unknown model ids surface as provider errors
  (`MODEL_UNAVAILABLE`). `MODEL_NOT_LIVE` is retired from docs/tests.
- `routes/agents.py` unchanged apart from the extra start field; `main.py` mounts the new
  providers router.

## Frontend

- `api/types.ts`: `ProviderId`, `ProviderInfo`/`ProviderModel`, `Agent.provider`,
  `AgentRunStart.provider`.
- `api/endpoints.ts`: `providers: '/providers'` (list).
- `shared/constants.ts`: replace `MODEL_IDS`/`MODEL_LABELS`/`LIVE_MODEL_IDS` with
  `FALLBACK_PROVIDERS` (mirrors the backend table), provider labels, `inferProvider(model)` and
  `defaultModelFor(providerId)`. Keeps the editor usable if `/api/providers` fails.
- `AgentEditorPage.tsx`:
  - Fetch `/api/providers` on mount (fallback constants on failure); keep the agent load
    independent so the form never blocks on discovery.
  - Draft gains `provider`; provider select above the model select; model options come from the
    chosen provider. If a saved model is missing from the catalog, inject it as an option so
    saving cannot silently change it. Changing provider selects that provider's `defaultModel`.
  - Payload includes `provider`; unsaved/dirty behavior unchanged.
- `AgentRunPanel.tsx`: props gain `provider` and `providerConfigured`; Run is disabled with
  “No API key configured for <provider> on the server.” when the provider is unconfigured.
  Copy becomes provider-neutral (“streams the model's reply”).
- `AgentsPage.tsx` badge shows `provider · modelLabel`; overview/auth-intro copy updated to say
  multiple providers.

## Config and ops

- `backend/requirements.txt`: add `openai>=3,<4` (3.61.0 is current as of 2026-12-01; inspect
  `chat.completions.create` and `models.list` signatures in the installed 3.x before writing the
  adapter — do not assume 1.x shapes). No `mistralai` or `google-genai` needed.
- `compose.yaml`: pass `DEEPSEEK_API_KEY`, `OPENAI_API_KEY`, `GEMINI_API_KEY`,
  `MISTRAL_API_KEY` with `${VAR:-}` alongside the existing Anthropic key.
- `.env` stays gitignored; docs gain a table of the five keys and which provider each unlocks.
- `doc/environment-variables.md`, `doc/api.md` (providers endpoint + agent.provider + start
  frame), `doc/architecture.md` (transport table, discovery cache), `doc/run-locally.md`,
  `doc/deployment.md`, `doc/testing.md`, `CLAUDE.md`, `journal.md`.

## Tests

- **Backend:**
  - `test_providers.py` — auth required; all five listed; configured flags from settings
    overrides; fallbacks with no keys; discovery results used when a fake discovery is injected;
    cache hit avoids a second call; filters drop non-chat ids.
  - `test_llm_adapters.py` — gateway selection per provider (monkeypatched constructors assert
    `base_url` and `max_tokens` field); missing key → 503 naming the env var; OpenAI-compatible
    adapter with a fake `openai` client: deltas, usage, `length`→`max_tokens`,
    `content_filter`→`refusal`, auth/rate-limit mapping; no `stream_options` for Gemini/Mistral.
  - Update `test_agents.py` — provider inference on create, explicit round-trip, unknown provider
    400. Update `test_live_runs.py` — agent provider passed through, start frame includes it,
    settings helper supplies per-provider keys.
- **Frontend:** editor renders provider select from a mocked `/api/providers`, switching provider
  resets the model to its default, an unknown saved model stays selectable, run panel disabled
  when `configured: false`; fixtures gain `provider`.
- All provider tests use fakes; `conftest` keeps every provider key blank.

## Verification

1. `npm run lint`, `npm test`, `npm run typecheck`, `npm run build`.
2. Deploy; `GET /api/providers` with no keys returns five providers, `configured:false`, fallback
   models; a run on any agent returns `503` naming that provider's env var.
3. With a real key present (DeepSeek is the user's provider): `configured:true` and discovered
   models; create a DeepSeek agent, stream a reply, Stop mid-stream; usage line appears when the
   provider reports it.
4. Migration: `0003` applies on boot; existing agents get the right provider (check the dev DB).
5. UI: provider switch changes the model list; non-configured providers are selectable but Run is
   disabled with the env-var message; existing agents still load.
6. Providers without a key cannot be verified live in this environment — adapter unit tests cover
   their request shape; this limitation is documented.

## Risks

- **OpenAI SDK 3.x drift**: the installed package is 3.61.0, two majors past the shapes most
  examples show. Verify `chat.completions.create(stream=True)`, `stream_options`, `models.list`
  and `max_completion_tokens` against the installed SDK before writing the adapter; the compiler
  and a mocked client test are the guard.
- **OpenAI-compatibility drift** (Gemini is beta): parameter rejections, usage absent, different
  finish reasons. Mitigated by per-provider flags, ignoring missing usage, and mapping unknown
  reasons to `end_turn`; worst case the run shows a provider error.
- **Model churn**: discovery is authoritative and cached; fallback lists are hints only.
- **Discovery latency/failure**: 5 s timeout, no retries, parallel, TTL cache, fallback.
- **Migration/backfill**: idempotent SQL; verify on the dev DB before deploy.
- **Unverified live paths** for OpenAI/Gemini/Mistral without keys; tests use fake clients.
- **Threadpool**: discovery runs in a request thread; the parallel executor is bounded at 5.

## Implementation order

1. Provider registry + OpenAI-compatible adapter + gateway selection + unit tests (no schema).
2. Migration `0003`, schema/provider fields, live-run plumbing, update tests; deploy API.
3. Catalog/discovery service + `/api/providers` + tests; Compose keys; deploy API.
4. Frontend types/endpoints/constants → editor provider+model selects → run panel configured
   state → tests; deploy web.
5. Verify no-key and DeepSeek-key paths; update docs and journal.

## Out of scope

Per-user provider keys, tool execution, live workflow execution (Phase 2 of the previous plan),
provider-specific effort/thinking controls, streaming reasoning tokens to the UI, billing.
