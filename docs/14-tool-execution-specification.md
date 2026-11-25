# 14 — Tool Execution Specification

Cross-references: `08-security-specification.md`, `12-agent-contracts.md`, `24-docker-execution-specification.md`.

Tools are mediated: agents never gain unrestricted host access. Every tool call is validated against the invoking agent's contract before dispatch, then logged before and after execution.

## Common Tool Interface

```python
class Tool(Protocol):
    name: str

    async def execute(self, input: ToolInput, context: ExecutionContext) -> ToolOutput: ...
```

```python
@dataclass
class ToolInput:
    arguments: dict
    requesting_agent: str
    mission_id: str

@dataclass
class ToolOutput:
    success: bool
    result: dict
    evidence: Evidence | None
    error: str | None
```

## filesystem

- **Purpose:** read/write files within the mission workspace.
- **Input:** `{ "operation": "read|write|list", "path": "string" }`
- **Output:** file content / directory listing / write confirmation.
- **Permissions:** jailed to `mission_workspace_root`; path traversal rejected.
- **Security restrictions:** no writes outside workspace; no symlink-following outside workspace.
- **Timeout:** short (sub-second expected; 5s hard cap).
- **Failure handling:** returns `success: false` with error detail; does not raise uncaught to the agent.
- **Logging:** every call logged as a `tool_calls` row with redacted arguments.

## git

- **Purpose:** version control operations.
- **Input:** `{ "operation": "log|diff|show|commit|checkpoint|rollback", "args": {} }`
- **Output:** commit sha, diff text, or operation confirmation.
- **Permissions:** restricted to the mission's checked-out repository; `push`/`force-push`/history-rewrite disabled by default (see `23-git-workflow.md`).
- **Security restrictions:** destructive operations require explicit controller-level authorization (e.g. the ROLLBACK state itself invoking checkpoint restoration), never a bare agent request.
- **Timeout:** 30s default.
- **Failure handling:** git errors captured as evidence, not swallowed.
- **Logging:** every operation logged; commits also produce a `git_operations` row.

## shell

- **Purpose:** execute an allowlisted command (primarily `pytest`), always inside Docker.
- **Input:** `{ "command_pattern": "string", "args": ["string"] }` validated against an allowlist.
- **Output:** stdout, stderr, exit code.
- **Permissions:** allowlist-only; arbitrary shell strings rejected (see `08-security-specification.md` §6).
- **Security restrictions:** always routed through the Execution layer's Docker container, never run on host.
- **Timeout:** configurable per invocation, default DECISION REQUIRED (proposed: 2 minutes for a test run).
- **Failure handling:** non-zero exit or timeout produces `Failure` evidence classified accordingly.
- **Logging:** full stdout/stderr captured (secret-redacted) in `tool_calls.result`.

## docker

- **Purpose:** container lifecycle management for isolated execution (build, run, stop, remove).
- **Input:** `{ "operation": "build|run|stop|remove", "spec": {} }`
- **Output:** container ID, exit code, resource usage stats.
- **Permissions:** only the Execution layer's internal callers (Tester's test run, Debugger's re-run, DEPLOY step) invoke this — agents do not call `docker` directly; they call `shell`, which is implemented on top of `docker` (see `04-software-architecture.md` §9).
- **Security restrictions:** resource limits enforced per `24-docker-execution-specification.md`; network disabled by default during execution steps.
- **Timeout:** enforced per container per configuration.
- **Failure handling:** container failures (OOM kill, timeout kill) produce classified evidence.
- **Logging:** container lifecycle events logged; resource usage persisted for observability.

## HTTP/API client

- **Purpose:** outbound HTTP calls needed for a mission (e.g. hitting a locally deployed app's health endpoint during OBSERVE).
- **Input:** `{ "method": "string", "url": "string", "headers": {}, "body": {} }`
- **Output:** status code, response body, latency.
- **Permissions:** restricted to `localhost`/mission-internal endpoints by default; arbitrary external URLs rejected unless explicitly allowlisted per mission config (DECISION REQUIRED default: localhost-only in V1).
- **Timeout:** 10s default.
- **Failure handling:** non-2xx or timeout produces evidence; not a raw exception.
- **Logging:** logged, with request/response bodies redacted for anything matching secret patterns.

## Repository inspection

- **Purpose:** higher-level read helper (built on `filesystem` + `git`) that produces a bounded repository digest for the Planner (file tree, key file summaries) rather than requiring many raw filesystem calls.
- **Permissions:** read-only, same jail as `filesystem`.
- **Timeout/failure/logging:** as per `filesystem`/`git`.

## Log inspection

- **Purpose:** read execution/container logs for OBSERVE and DIAGNOSE.
- **Permissions:** read-only, scoped to the mission's own containers/log files.
- **Timeout/failure/logging:** as per `filesystem`.

## General Rule

Tools are mediated through NEXUS's Tool Layer, never exposed as unrestricted host access to any agent — this is the concrete implementation of the security principle in `08-security-specification.md` §2–4.
