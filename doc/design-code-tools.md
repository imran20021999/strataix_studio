# Design: code tools (draft)

Status: **A built (2026-12-03); B is a draft for review, nothing built.** Phase 5 of "every tool kind" (after knowledge base,
agent-as-tool, MCP server and provider web search).

## 1. What we are building

Two separate things share the word "code"; they have very different risks:

| | A. Built-in **Code interpreter** | B. User-written **code tools** (`kind=code`) |
|---|---|---|
| Who writes the code | The model, during a run | The user, in the Tools page |
| Where it runs | The provider's sandbox (Anthropic code execution server tool) | **Our** sandbox |
| Pattern | Same as web search: provider-hosted, `hostedTools` | New tool kind, new service |
| New attack surface for us | Almost none | Large: arbitrary code on our hardware |

**Recommendation: build A first** (small, reuses the web-search plumbing), then B behind the
controls below. A user who wants "the agent can calculate / transform data" is usually served by A.
B is for deterministic logic the user owns (pricing rules, parsing a vendor format, scoring).

### A. Code interpreter (provider-hosted) — built
Built with `code_execution_20260521`; see `doc/architecture.md` (hosted tools) and `doc/api.md`.
- Anthropic only: add `code_interpreter` to the Anthropic `hosted_tools`; the gateway sends the
  provider's code execution server tool. Exact tool version and result block types are confirmed
  against the Anthropic docs at build time (they change; do not hard-code from memory).
- Results arrive as server-tool blocks: replayed verbatim through `provider_content` exactly like
  web search, progress shown as `tool:start` / `tool:end` (summary: exit code, output size).
- Caveat to note in the UI: this has its own provider charges. Other providers show "Not available".
- If web search and code execution are both on, follow the provider's guidance on combining them
  (the newer web search version already runs code internally; check before declaring both).

## 2. B — user code tools: what the user sees

- New chooser card **Code function** in Tools. Fields: name, description (shown to the model),
  **parameters** (the same parameter list HTTP tools use → JSON schema for the model), and a
  **Python** code box with a fixed entry point:

  ```python
  def run(args: dict) -> object:
      # args: the parameters the model filled in
      return {"total": args["price"] * args["qty"]}
  ```
- Return value is JSON-serialised (or `str()` if not serialisable) and given to the model.
  Uncaught exceptions become an error result with the last line of the traceback only.
- **Test run** button in the editor: runs the saved code with sample args the user types, shows
  output, error, duration. Same sandbox, same limits.
- v1 language: **Python 3.13, standard library only.** No `pip install`. A small vetted package set
  (e.g. `python-dateutil`) can come later, baked into the image, never installed per user.

## 3. Threat model

Signup is open, so **assume the code author is hostile**. They can submit any code and trigger it
as often as their rate limit allows (via Test run or an agent run).

What must stay safe:

| Asset | Threat |
|---|---|
| Provider keys, `DATABASE_URL`, session secrets (API env) | Read environment / files, exfiltrate |
| Other users' data in Postgres | Connect to the DB |
| The host and other containers | Container escape, Docker socket |
| Internet at large | Use us as an attack / spam / crypto-mining relay, SSRF into the LAN |
| Availability | Fork bombs, memory bombs, infinite loops, disk fill, huge output |
| Other users' code runs | Leave a process or file behind that a later job reads or alters |

Out of scope for v1: side channels between concurrent jobs (timing), kernel 0-days (see §7).

## 4. Architecture

```
api container ──(unix socket on a shared volume)──▶ sandbox container
                                                     runner (asyncio, root, no network)
                                                       └─ per job: fork → setuid(job uid)
                                                          → rlimits → exec python3 -I -S harness
```

**Separate `sandbox` service** in `compose.yaml`. The API never executes user code itself.

Container settings:
- `network_mode: none` — no interfaces except loopback. Nothing to reach: not the DB, not the
  internet, not the API. This one setting removes exfiltration, SSRF and relay abuse.
- No environment secrets: none of the provider keys or DB URL are passed to it.
- `read_only: true` root filesystem; writable only `tmpfs` at `/jobs` (size-capped, e.g. 64 MB,
  `noexec` except the interpreter's own needs) and the socket volume.
- `cap_drop: [ALL]`, add back only `SETUID`, `SETGID`, `KILL` (to switch to job uids and clean up);
  `security_opt: [no-new-privileges:true]`; default seccomp profile kept.
- Container-wide ceilings: `mem_limit` (e.g. 512 MB), `cpus: 1.0`, `pids_limit: 128`.
- No Docker socket, no host mounts other than the socket volume.
- Image: `python:3.13-alpine` (same family as the API), no compilers, no package managers at
  runtime, `ulimit -c 0`.

Transport: the runner listens on `/run/sandbox/runner.sock` (shared named volume, mode 0660 to a
shared group). Because the sandbox has no network, a unix socket is the only way in. Protocol: one
JSON request per connection `{code, args, limits}` → one JSON response
`{ok, output, error, duration_ms, truncated}`; request body capped at 64 KB of code + 32 KB args.

## 5. Per-job isolation (inside the runner)

For each job:
1. Take a **job uid from a pool** (e.g. 20 uids, 60000–60019), never the runner's own uid, never
   reused while a previous holder still has processes.
2. Create `/jobs/<random>` owned by that uid, mode 0700; write the harness and user code there.
3. `fork`, then in the child: new session/process group, `setgroups([])`, `setgid`, `setuid` to the
   job uid, then `setrlimit`:
   - `RLIMIT_CPU` 5 s (hard 6), wall-clock timeout 10 s enforced by the runner
   - `RLIMIT_AS` 256 MB, `RLIMIT_NPROC` 16, `RLIMIT_FSIZE` 8 MB, `RLIMIT_NOFILE` 64,
     `RLIMIT_CORE` 0
4. `exec python3 -I -S harness.py` with an **empty environment** (only `PATH`, `LANG`,
   `PYTHONDONTWRITEBYTECODE=1`), cwd = the job dir. `-I` ignores user site and env vars.
5. The harness reads args from stdin, imports the user module, calls `run(args)`, writes one JSON
   envelope to stdout. stdout/stderr are read with a hard cap (64 KB); the rest is dropped and
   `truncated: true` set.
6. On exit or timeout: `SIGKILL` the whole process group, then kill **every process owned by the
   job uid** (catches double-forked escapes from the group), delete the job dir, release the uid.

Concurrency: a semaphore of 4 jobs; more requests get an immediate "sandbox busy" error result
(no unbounded queue). Per-user rate limit in the API: e.g. 30 code runs per minute.

The harness is not a security boundary (Python-level restrictions are always bypassable); the
boundaries are the container (no network, no secrets) and the uid + rlimits per job.

## 6. API side

- `kind=code`; `config = {"language": "python", "code": "..."}`, code ≤ 64 KB, parameters reuse
  the HTTP parameter model. Validation: code must define `run` (checked with `ast.parse`, never
  executed in the API).
- New framework-free client `app/tools/code_client.py` (`SandboxClient` protocol,
  `RemoteSandboxClient` over the unix socket, 15 s socket timeout). Tests use a fake client;
  the real runner gets its own test suite (§8).
- `services/tool_runtime.py` wraps each code tool as a `ToolDef`; failures, timeouts and
  "sandbox unavailable" become error results, never a crashed run.
- `POST /api/tools/{id}/test` `{args}` for the editor's Test run (owner-scoped, rate limited).
- New setting `CODE_TOOLS_ENABLED` (default **false**). Off ⇒ the chooser card is hidden, existing
  code tools are left out of runs, and Test run returns `503 CODE_TOOLS_DISABLED`.
- Nothing about the code or its output is logged beyond job id, user id, duration, exit status.

## 7. Known limits and hardening path

- **Shared kernel.** A kernel exploit from inside the job escapes to the host. Mitigation for any
  real deployment: run the sandbox service under **gVisor** (`runtime: runsc`) or a microVM
  (Firecracker / Kata). Docker Desktop on this Mac makes gVisor awkward, so v1 relies on the
  controls above and **must not be enabled on a public deployment without gVisor or equivalent**.
  This goes in `doc/deployment.md` as a hard requirement.
- Timing side channels between concurrent jobs: accepted for v1.
- CPU fairness between users: semaphore + per-user rate limit only.
- No persistent state between calls by design; users who need state use an HTTP tool to their own
  service.

## 8. Tests (before enabling)

Runner escape suite, each must fail safely with a clear error result:
network (`socket.create_connection` to DB and to a public IP), reading `/proc/1/environ` and
`os.environ` for keys, writing outside the job dir and to `/`, fork bomb, `while True` loop,
memory bomb, 10 MB of output, a 1 GB file, a background process left running (must be gone before
the next job with the same uid), reading another job's directory, `ctypes`/`os.setuid(0)`,
importing a missing module, a non-JSON return value, a 70 KB code body.
Plus API tests with the fake client (kind validation, owner scoping, disabled flag, error mapping)
and frontend tests for the editor and Test run.

## 9. Open questions for review

1. Build A (provider code interpreter) first, as recommended?
2. Is Python-only, stdlib-only acceptable for v1?
3. Limits: 5 s CPU / 10 s wall / 256 MB / 64 KB output — too tight, too loose?
4. Agree that B stays behind `CODE_TOOLS_ENABLED=false` until a gVisor (or microVM) deployment
   exists, and is never enabled on a public host without it?
