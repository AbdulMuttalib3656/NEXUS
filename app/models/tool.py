"""
Core tool interface data models.

Defines the shared data contracts used across all NEXUS tools.
Source: docs/14-tool-execution-specification.md §Common Tool Interface
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class EvidenceKind(str, Enum):
    """Classification of evidence produced by a tool or agent."""

    SUCCESS = "success"
    TEST_PASS = "test_pass"
    TEST_FAIL = "test_fail"
    GIT_COMMIT = "git_commit"
    DEPLOYMENT = "deployment"
    OBSERVATION = "observation"
    FAILURE = "failure"
    RESOURCE_EXHAUSTION = "resource_exhaustion"
    TIMEOUT = "timeout"
    PERMISSION_DENIED = "permission_denied"


@dataclass
class Evidence:
    """
    Structured evidence produced by tool calls and agent actions.

    Evidence is the unit of information passed to the Transition Evaluator
    (Phase 2). In Phase 1 this type is defined but not yet consumed by a
    state machine.
    """

    kind: EvidenceKind
    payload: dict[str, Any] = field(default_factory=dict)
    id: str = field(default_factory=lambda: str(uuid.uuid4()))

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind.value,
            "payload": self.payload,
        }


@dataclass
class ToolInput:
    """
    Input to any tool invocation.

    Source: docs/14-tool-execution-specification.md
    """

    arguments: dict[str, Any]
    requesting_agent: str  # "controller" for controller-initiated calls
    mission_id: str
    tool_name: str | None = None
    correlation_id: str = field(default_factory=lambda: str(uuid.uuid4()))


@dataclass
class ToolOutput:
    """
    Output from any tool invocation.

    Source: docs/14-tool-execution-specification.md
    """

    success: bool
    result: dict[str, Any] = field(default_factory=dict)
    evidence: Evidence | None = None
    error: str | None = None
    duration_ms: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "success": self.success,
            "result": self.result,
            "evidence": self.evidence.to_dict() if self.evidence else None,
            "error": self.error,
            "duration_ms": self.duration_ms,
        }


@dataclass
class ExecutionContext:
    """
    Runtime context injected into tool executions.

    Carries the workspace root (filesystem jail), mission identifiers,
    and configuration needed for permission checks.
    """

    mission_id: str
    mission_workspace_root: str  # absolute path; filesystem tool jailed to this
    correlation_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    requesting_agent: str = "controller"
