"""
Tool Protocol, ToolRegistry, and PermissionPolicy.

Sources:
  docs/14-tool-execution-specification.md §Common Tool Interface
  docs/12-agent-contracts.md (agent → tool permission matrix)
  docs/08-security-specification.md §3–4

Security enforcement is deterministic code, NOT LLM instructions.
An agent requesting a tool outside its contract receives a ToolOutput
with success=False, and the violation is logged as a security event.
"""

from __future__ import annotations

import time
from typing import Protocol, runtime_checkable

from app.models.tool import Evidence, EvidenceKind, ToolInput, ToolOutput
from app.observability.logger import get_logger

_log = get_logger("app.tools.base")


# ------------------------------------------------------------------ #
# Permission matrix — from docs/12-agent-contracts.md                 #
# Format: { agent_name: {allowed_tool_names} }                        #
# "controller" is a special internal caller with no restrictions.      #
# ------------------------------------------------------------------ #
_AGENT_ALLOWED_TOOLS: dict[str, set[str]] = {
    # Planner: read-only filesystem + git
    "planner": {"filesystem", "git", "repo_inspect"},
    # Coder: filesystem read/write + git read/commit
    "coder": {"filesystem", "git"},
    # Tester: filesystem read/write for test files + shell (pytest) + git read
    "tester": {"filesystem", "shell", "git"},
    # Debugger: filesystem read/write + git read/commit + shell (pytest re-run)
    "debugger": {"filesystem", "git", "shell"},
    # Verifier: read-only filesystem + git + shell (re-run agent-visible tests)
    "verifier": {"filesystem", "git", "shell"},
    # Generalist: full agent capabilities across filesystem, git, shell, repo_inspect
    "generalist": {"filesystem", "git", "shell", "repo_inspect"},
    # Controller: all tools (checkpoint, rollback, http probe, log_inspect)
    "controller": {"filesystem", "git", "shell", "docker", "http", "repo_inspect", "log_inspect"},
}

# Write-capable operations per tool — used to enforce Verifier's read-only contract
_WRITE_OPERATIONS: dict[str, set[str]] = {
    "filesystem": {"write"},
    "git": {"commit", "checkpoint", "rollback"},
    "shell": set(),  # shell is always write-capable (execution side effect)
}

# Agents that may NOT perform write operations on any tool
_READ_ONLY_AGENTS: set[str] = {"planner", "verifier"}

# Only the controller may invoke rollback — per docs/14-tool-execution-specification.md §git
_ROLLBACK_ONLY_CONTROLLER: bool = True


def _check_permission(
    agent: str,
    tool_name: str,
    operation: str | None = None,
) -> tuple[bool, str]:
    """
    Return (allowed: bool, reason: str).

    Checks:
    1. Agent is in the known-agents set (or is "controller").
    2. Tool is in the agent's allowed set.
    3. Write operations blocked for read-only agents.
    4. Rollback blocked for non-controller.
    """
    agent_lower = agent.lower()

    if agent_lower == "controller":
        # Controller is trusted; all tools allowed.
        return True, "controller"

    allowed_tools = _AGENT_ALLOWED_TOOLS.get(agent_lower)
    if allowed_tools is None:
        return False, f"unknown agent '{agent}'"

    if tool_name not in allowed_tools:
        return False, (
            f"agent '{agent}' is not permitted to use tool '{tool_name}'; "
            f"allowed: {sorted(allowed_tools)}"
        )

    if operation == "rollback" and agent_lower != "controller":
        return False, (
            f"rollback may only be invoked by the controller, "
            f"not by agent '{agent}'"
        )

    if operation and agent_lower in _READ_ONLY_AGENTS:
        write_ops = _WRITE_OPERATIONS.get(tool_name, set())
        if operation in write_ops:
            return False, (
                f"agent '{agent}' is read-only and cannot perform "
                f"operation '{operation}' on tool '{tool_name}'"
            )

    return True, "permitted"


@runtime_checkable
class Tool(Protocol):
    """
    Common tool interface per docs/14-tool-execution-specification.md.

    All tool implementations must satisfy this Protocol.
    """

    name: str

    async def execute(self, inp: ToolInput) -> ToolOutput:
        """Execute the tool with the given input, return structured output."""
        ...


class PermissionDeniedError(Exception):
    """Raised internally when a permission check fails (before returning ToolOutput)."""


class ToolRegistry:
    """
    Registry of available tools with permission enforcement.

    Agents call tools exclusively through the ToolRegistry — they never
    import tool implementations directly (docs/04-software-architecture.md §7).

    On a permission violation:
    - Returns ToolOutput(success=False, error=...) to the caller
    - Logs a security event (docs/08-security-specification.md §3)
    - Does NOT raise — a denied tool call is a structured failure, not a crash
    """

    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        """Register a tool by its name. Duplicate names overwrite silently."""
        self._tools[tool.name] = tool

    def get(self, tool_name: str) -> Tool | None:
        return self._tools.get(tool_name)

    async def call(
        self,
        tool_name: str,
        inp: ToolInput,
        operation: str | None = None,
    ) -> ToolOutput:
        """
        Validate permission, then dispatch to the tool implementation.

        operation — the specific operation within the tool (e.g. "write",
        "commit", "rollback") used for fine-grained read-only enforcement.
        """
        start_ms = int(time.monotonic() * 1000)

        # 1. Permission check
        allowed, reason = _check_permission(
            inp.requesting_agent, tool_name, operation
        )
        if not allowed:
            _log.warning(
                f"SECURITY: tool call denied — {reason}",
                extra={
                    "agent": inp.requesting_agent,
                    "tool": tool_name,
                    "operation": operation,
                    "mission_id": inp.mission_id,
                    "correlation_id": inp.correlation_id,
                    "security_event": True,
                },
            )
            return ToolOutput(
                success=False,
                error=f"Permission denied: {reason}",
                evidence=Evidence(
                    kind=EvidenceKind.PERMISSION_DENIED,
                    payload={
                        "agent": inp.requesting_agent,
                        "tool": tool_name,
                        "operation": operation,
                        "reason": reason,
                    },
                ),
                duration_ms=int(time.monotonic() * 1000) - start_ms,
            )

        # 2. Tool lookup
        tool = self._tools.get(tool_name)
        if tool is None:
            return ToolOutput(
                success=False,
                error=f"Tool '{tool_name}' is not registered",
                duration_ms=int(time.monotonic() * 1000) - start_ms,
            )

        # 3. Dispatch
        _log.debug(
            f"Dispatching tool '{tool_name}' op='{operation}' for agent '{inp.requesting_agent}'",
            extra={
                "tool": tool_name,
                "operation": operation,
                "mission_id": inp.mission_id,
                "correlation_id": inp.correlation_id,
            },
        )
        result = await tool.execute(inp)
        result.duration_ms = int(time.monotonic() * 1000) - start_ms

        _log.debug(
            f"Tool '{tool_name}' returned success={result.success}",
            extra={
                "tool": tool_name,
                "success": result.success,
                "duration_ms": result.duration_ms,
                "mission_id": inp.mission_id,
            },
        )
        return result

    def registered_names(self) -> list[str]:
        return sorted(self._tools.keys())
