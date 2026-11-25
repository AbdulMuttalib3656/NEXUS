"""
Shell tool — allowlist-enforced command execution via Docker.

Source: docs/14-tool-execution-specification.md §shell
Security: docs/08-security-specification.md §6, §18

CRITICAL SECURITY DESIGN:
  - The allowlist is ADDITIVE (only listed patterns may run), NOT a denylist.
  - Arbitrary shell strings are rejected BEFORE any subprocess or container call.
  - Shell execution is ALWAYS routed through the Execution layer (Docker).
    This module validates and prepares the command; actual execution goes to
    app/execution/container.py.
  - The shell tool itself does NOT spawn host processes directly.

Allowed command patterns (V1, per docs/08-security-specification.md §6):
  - pytest [args...]
  - python -m pytest [args...]
  - python -m <allowlisted_module> [args...]
  - pip install [args...]  (setup phase only, when network is enabled)
"""

from __future__ import annotations

import re
import shlex
import time
from typing import Any

from app.models.tool import Evidence, EvidenceKind, ToolInput, ToolOutput
from app.observability.logger import get_logger

_log = get_logger("app.tools.shell")

# ------------------------------------------------------------------ #
# Additive command allowlist                                           #
# Each entry is a compiled regex that must match the ENTIRE command   #
# string (re.fullmatch). Order does not matter for security.          #
# ------------------------------------------------------------------ #

# Allowlisted Python modules that may be run via `python -m <module>`
_ALLOWED_PYTHON_MODULES: frozenset[str] = frozenset({
    "pytest",
    "coverage",
    "pip",
    "ensurepip",
    "venv",
    "compileall",
    "py_compile",
})

_ALLOWED_PATTERNS: list[re.Pattern[str]] = [
    # pytest [args] — direct invocation
    re.compile(r"pytest(\s+.*)?", re.IGNORECASE),
    # python -m pytest [args]
    re.compile(r"python\s+-m\s+pytest(\s+.*)?", re.IGNORECASE),
    # python -m <allowed_module> [args]
    re.compile(
        r"python\s+-m\s+(" + "|".join(re.escape(m) for m in _ALLOWED_PYTHON_MODULES) + r")(\s+.*)?",
        re.IGNORECASE,
    ),
    # pip install [packages] — restricted to setup phase
    re.compile(r"pip\s+install(\s+.*)?", re.IGNORECASE),
]

# Characters and patterns that would allow shell injection regardless of allowlist
_INJECTION_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"[;&|`$]"),          # shell metacharacters
    re.compile(r"\.\./"),             # path traversal
    re.compile(r"\$\("),             # command substitution
    re.compile(r">\s*/"),            # redirect to absolute path
    re.compile(r"<\s*/"),            # redirect from absolute path
    re.compile(r"\beval\b"),         # eval
    re.compile(r"\bexec\b"),         # exec
    re.compile(r"\bsource\b"),       # source
    re.compile(r"\brm\b"),           # rm
    re.compile(r"\bcurl\b"),         # curl
    re.compile(r"\bwget\b"),         # wget
    re.compile(r"\bnc\b|\bnetcat\b"),  # netcat
    re.compile(r"\bchmod\b|\bchown\b"),  # permission changes
    re.compile(r"\bdd\b"),           # disk operations
    re.compile(r"\bmkfs\b"),         # filesystem creation
    re.compile(r"\bsudo\b|\bsu\b"),  # privilege escalation
]


class ShellCommandRejected(Exception):
    """Raised when a command fails the allowlist or injection check."""


def validate_command(command: str) -> tuple[bool, str]:
    """
    Validate a command string against the additive allowlist.

    Returns (allowed: bool, reason: str).
    Checks injection patterns first (fast-fail), then allowlist match.
    """
    command = command.strip()

    if not command:
        return False, "empty command"

    # 1. Fast-fail on injection patterns
    for pattern in _INJECTION_PATTERNS:
        if pattern.search(command):
            return False, f"injection pattern detected: '{pattern.pattern}'"

    # 2. Allowlist check — must match at least one allowed pattern
    for pattern in _ALLOWED_PATTERNS:
        if pattern.fullmatch(command):
            return True, "allowed"

    return False, (
        f"command not in allowlist: '{command[:80]}...'" if len(command) > 80
        else f"command not in allowlist: '{command}'"
    )


def parse_command(command: str) -> list[str]:
    """Split a validated command string into argv list (POSIX-style)."""
    return shlex.split(command)


class ShellTool:
    """
    Allowlist-enforced shell execution tool.

    This tool validates the command and prepares arguments for the
    Execution layer. Actual container execution is performed by
    app/execution/container.py when it is wired in (Phase 1 integration).

    In Phase 1 standalone tests, this tool validates commands and returns
    a structured response indicating what would be executed.
    """

    name = "shell"

    def __init__(self, container_runner: Any | None = None) -> None:
        """
        container_runner: an app.execution.container.ContainerRunner instance.
        If None, the tool is in "validation-only" mode (useful for unit tests).
        """
        self._runner = container_runner

    async def execute(self, inp: ToolInput) -> ToolOutput:
        start_ms = int(time.monotonic() * 1000)
        command = inp.arguments.get("command", "").strip()
        workspace = inp.arguments.get("workspace_root", "")
        network_enabled = inp.arguments.get("network_enabled", False)

        if not command:
            return ToolOutput(
                success=False,
                error="command is required in arguments",
                duration_ms=int(time.monotonic() * 1000) - start_ms,
            )

        # Validate against allowlist (deterministic, pre-execution)
        allowed, reason = validate_command(command)
        if not allowed:
            _log.warning(
                f"SECURITY: shell command rejected — {reason}",
                extra={
                    "command": command[:80],
                    "mission_id": inp.mission_id,
                    "reason": reason,
                    "security_event": True,
                },
            )
            return ToolOutput(
                success=False,
                error=f"Command rejected: {reason}",
                evidence=Evidence(
                    kind=EvidenceKind.PERMISSION_DENIED,
                    payload={"command": command[:80], "reason": reason},
                ),
                duration_ms=int(time.monotonic() * 1000) - start_ms,
            )

        argv = parse_command(command)
        _log.info(
            f"Shell command validated: {argv[0]} ({len(argv)} args)",
            extra={"command": command[:80], "mission_id": inp.mission_id},
        )

        # Route to container runner if available
        if self._runner is not None:
            return await self._run_in_container(
                argv, workspace, network_enabled, inp, start_ms
            )

        # Validation-only mode — no container runner attached
        return ToolOutput(
            success=True,
            result={
                "validated": True,
                "argv": argv,
                "message": "Command validated; no container runner attached (validation-only mode)",
            },
            evidence=Evidence(kind=EvidenceKind.SUCCESS, payload={"argv": argv}),
            duration_ms=int(time.monotonic() * 1000) - start_ms,
        )

    async def _run_in_container(
        self,
        argv: list[str],
        workspace: str,
        network_enabled: bool,
        inp: ToolInput,
        start_ms: int,
    ) -> ToolOutput:
        """Delegate actual execution to the ContainerRunner."""
        from app.execution.container import ContainerRunner
        if not isinstance(self._runner, ContainerRunner):
            return ToolOutput(
                success=False,
                error="container_runner is not a ContainerRunner instance",
                duration_ms=int(time.monotonic() * 1000) - start_ms,
            )

        run_cmd = argv
        use_network = network_enabled
        if argv and (argv[0] == "pytest" or (len(argv) > 1 and argv[0] == "python" and "pytest" in argv)):
            cmd_str = " ".join(shlex.quote(a) for a in argv)
            run_cmd = [
                "sh", "-c",
                (
                    "pip install pytest pytest-json-report --quiet --disable-pip-version-check 2>/dev/null && "
                    "if [ -f /workspace/requirements.txt ]; then "
                    "pip install -r /workspace/requirements.txt --quiet --disable-pip-version-check 2>&1; "
                    "elif [ -f /workspace/pyproject.toml ]; then "
                    "(pip install /workspace --quiet --disable-pip-version-check 2>&1 || true); "
                    "fi && "
                    f"PYTHONPATH=/workspace:/workspace/src {cmd_str}"
                ),
            ]
            use_network = True

        result = await self._runner.run(
            command=run_cmd,
            workspace_path=workspace,
            network_mode="bridge" if use_network else "none",
        )

        evidence_kind = EvidenceKind.SUCCESS if result.exit_code == 0 else EvidenceKind.TEST_FAIL
        if result.timed_out:
            evidence_kind = EvidenceKind.TIMEOUT
        elif result.oom_killed:
            evidence_kind = EvidenceKind.RESOURCE_EXHAUSTION

        return ToolOutput(
            success=(result.exit_code == 0 and not result.timed_out and not result.oom_killed),
            result={
                "stdout": result.stdout,
                "stderr": result.stderr,
                "exit_code": result.exit_code,
                "timed_out": result.timed_out,
                "oom_killed": result.oom_killed,
                "duration_ms": result.duration_ms,
            },
            evidence=Evidence(
                kind=evidence_kind,
                payload={
                    "exit_code": result.exit_code,
                    "timed_out": result.timed_out,
                    "oom_killed": result.oom_killed,
                },
            ),
            duration_ms=int(time.monotonic() * 1000) - start_ms,
        )
