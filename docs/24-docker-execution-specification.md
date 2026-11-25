# 24 — Docker Execution Specification

Cross-references: `08-security-specification.md` §5, §8, §17, `14-tool-execution-specification.md` (`docker`, `shell` tools), `03-hardware-specification.md`.

## Container Lifecycle

```mermaid
flowchart LR
    Create[Create container] --> Mount[Mount workspace read/write]
    Mount --> SetLimits[Apply CPU/memory limits]
    SetLimits --> Run[Run command]
    Run --> Collect[Collect stdout/stderr/exit code]
    Collect --> Stats[Collect resource usage stats]
    Stats --> Cleanup[Stop + remove container]
```

Every execution is ephemeral: a fresh container per invocation (per test run, per repair verification, per deploy simulation), never a long-lived container reused across mission phases, to avoid state leakage between steps.

## Image Creation

- V1 uses pre-built base images per target-application stack (e.g. `python:3.11-slim` for the bounded FastAPI target application, see `01-product-requirements.md` §37 source) with dependency installation happening at container start (setup step, network enabled) rather than baking a fresh image per mission — simpler for V1, at the cost of some setup latency per run.
- DECISION REQUIRED / future optimization: pre-building a mission-specific image once dependencies are known, to speed up repeated test runs within the same mission — deferred, not needed for V1 correctness.

## Resource Limits

| Limit | Default | Enforced via |
|---|---|---|
| CPU | 1 core (`EXEC_CPU_LIMIT`) | Docker `--cpus` |
| Memory | 512 MB (`EXEC_MEMORY_LIMIT_MB`) | Docker `--memory` |
| Wall-clock timeout | per-state, see `21-configuration-specification.md` | application-level timer + container kill |

## CPU Limits

Enforced via the Docker resource-limit API/CLI flag at container creation; not adjustable by any agent.

## Memory Limits

Same mechanism; an OOM-killed container produces a `Failure` classified `resource_exhaustion` (see `08-security-specification.md` §17).

## Timeout

Enforced by the Execution layer wrapping the container run with an application-level timer; on timeout, the container is forcibly stopped and the invocation recorded as a timeout failure, distinct from a normal non-zero exit.

## Filesystem Isolation

Only the mission workspace directory is mounted into the container (read/write); no other host path is mounted. The container has no access to the NEXUS backend's own filesystem, database credentials, or other missions' workspaces.

## Network Isolation

- **Setup step** (dependency installation): network enabled (`EXEC_NETWORK_ENABLED_SETUP=true`), needed to fetch packages.
- **Test/execution step:** network disabled by default (`EXEC_NETWORK_ENABLED_RUNTIME=false`), reducing exfiltration surface for a step running agent/repo-authored code.
- **Deploy/observe simulation:** network scoped to localhost-only by default (matches the HTTP tool's default restriction, `14-tool-execution-specification.md`).

## Mounted Directories

Only `{mission_workspace_root}` is mounted, at a fixed in-container path (e.g. `/workspace`), consistent across all tool implementations so paths don't need per-call translation.

## Environment Variables

Only an explicit, minimal set of environment variables needed for the specific execution step (e.g. `PYTHONPATH`, test-framework config) are passed into the container — NEXUS's own secrets (`GROQ_API_KEY`, `DATABASE_URL`, `NEXUS_API_KEY`) are never passed into an execution container, since the code running there is untrusted.

## Artifact Collection

Test output, coverage files, and build artifacts produced inside the container are collected from the mounted workspace after the container exits, before cleanup, and persisted as needed (e.g. `test_results.details`).

## Test Execution

The `shell` tool's `pytest` invocation runs inside this container model exclusively — there is no path by which pytest (or any repo-authored code) executes directly on the host.

## Independent Evaluator Execution (audit addition)

The Independent Evaluator's hidden-test run follows the same ephemeral-container model as §Container Lifecycle above, with one additional constraint: it always uses a **fresh container distinct from any container an agent invoked during the mission** (never reusing a Tester/Debugger/Verifier container, even if one is still warm), so no agent-controlled process can observe the hidden test files via a shared container filesystem or process table, even transiently. This is the execution-level enforcement of the isolation principle in `08-security-specification.md` §22 and is asserted directly by the test in `09-testing-plan.md` §13 ("no container ID reuse").

## Deployment Simulation

DEPLOY state runs a build + smoke-start of the target application inside a container with the localhost-only network policy (§Network Isolation), and OBSERVE polls a health endpoint against that container's exposed port from the host side (via the HTTP tool, itself localhost-restricted).

## Cleanup

Containers are always stopped and removed after use, including on failure/timeout/exception paths (`try/finally`-style guarantee at the Execution layer level) — no orphaned containers should accumulate across a benchmark run. A periodic `docker system prune`-style safety net is a reasonable operational script (`scripts/`) but not a substitute for correct per-invocation cleanup.
