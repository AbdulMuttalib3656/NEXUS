# Architecture

## Mission lifecycle

```
PLAN -> IMPLEMENT -> TEST -> DEPLOY -> OBSERVE -> VERIFY -> RELEASE
                       |                   ^
                       v                   |
                   DIAGNOSE -> REPAIR -----+        (bounded retries)
                       |
                       v
                   ROLLBACK -> FAILED               (budget exhausted)
```

`app/state_machine/runtime.py` holds the transition table. The controller
(`app/controller/lifecycle.py`) is the only code allowed to change a mission's
state. Agents return *evidence* such as test output, exit codes and diffs, and the
controller decides the next state from that evidence. An LLM never picks the
transition itself.

## Components

| Module | Job |
|---|---|
| `app/agents` | Planner, coder, tester, debugger, verifier. Each one has a fixed tool allowlist. |
| `app/llm` | Groq client plus a call/token budget for each mission. |
| `app/tools` | Filesystem, shell, git, http and repo-inspect tools. Arguments are validated at the tool boundary, and paths are jailed to the workspace. |
| `app/execution` | Runs code in Docker with CPU, memory, network and timeout limits. Secrets are stripped from the container env. |
| `app/git` | Creates checkpoints (commits and tags) after each good step and rolls back on failure. |
| `app/recovery` | Retry budget and repeated-hypothesis detection, so the debugger can't loop on the same wrong fix. |
| `app/benchmark` | Task loader, three experiment conditions, fault injection and the hidden evaluator. |
| `app/services` | Mission, demo, build-new and artifact services, plus the GitHub PR publisher. |
| `app/api` | FastAPI routes, an SSE stream for live progress, and the API-key/rate-limit guard. |
| `frontend/` | Dashboard written in plain JS, with no build step. |

## Security model

- **Write requests:** these need an `X-API-Key` header and are rate limited per IP (30 per minute).
- **CORS:** limited to the dashboard origin (`NEXUS_CORS_ORIGINS`).
- **Generated code:** only ever runs inside a container, never on the host.
- **Path traversal:** blocked for `..`, absolute paths, symlinks and Windows-style paths.
- **Hidden evaluation:** hidden acceptance tests live outside agent context. Only the evaluator mounts them.
- **Publishing:** only `RELEASE` missions can be published to GitHub. The token goes in an HTTP header, never into the remote URL or the logs.
