"""
Agent-layer domain models (Phase 3).

Defines shared data contracts for agent inputs, outputs, roles, and errors.
Source: docs/12-agent-contracts.md, docs/05-ai-specification.md §7
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from app.models.tool import Evidence


class AgentRole(str, Enum):
    """The five specialist agents defined in docs/12-agent-contracts.md."""

    PLANNER = "planner"
    CODER = "coder"
    TESTER = "tester"
    DEBUGGER = "debugger"
    VERIFIER = "verifier"


@dataclass
class AgentContext:
    """
    Per-invocation context injected into every agent.

    The controller assembles this from persisted mission state before
    calling the agent.  Agents are stateless — all «memory» is here.

    Source: docs/12-agent-contracts.md §Common Agent Interface,
            docs/05-ai-specification.md §5
    """

    mission_id: str
    state_name: str              # current MissionState value, e.g. "PLAN"
    acceptance_criteria: list[str]
    prior_evidence: list[Evidence] = field(default_factory=list)
    # Bounded digest of prior history; controller assembles this,
    # never raw full history (token-budget management).
    mission_digest: dict[str, Any] = field(default_factory=dict)
    workspace_path: str | None = None
    config_overrides: dict[str, Any] = field(default_factory=dict)


@dataclass
class AgentOutput:
    """
    Structured result returned by every agent invocation.

    Agents produce proposals and evidence; they do NOT drive state transitions.
    The controller consumes AgentOutput and decides whether evidence satisfies
    the next transition gate.

    Source: docs/12-agent-contracts.md §Common Agent Interface
    """

    agent: AgentRole
    mission_id: str
    summary: str
    # Agent-specific structured result (Planner plan_steps, Coder diff, etc.)
    structured_result: dict[str, Any] = field(default_factory=dict)
    # Structured Evidence objects ready for the controller's Transition Evaluator
    evidence: list[Evidence] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    # Tool call requests the agent proposes; controller dispatches via ToolRegistry
    tool_calls_requested: list[dict[str, Any]] = field(default_factory=list)

    @property
    def succeeded(self) -> bool:
        return not self.errors


class AgentError(Exception):
    """Raised when an agent invocation fails irrecoverably."""

    def __init__(self, agent: AgentRole, reason: str) -> None:
        self.agent = agent
        self.reason = reason
        super().__init__(f"[{agent.value}] {reason}")


class ContractViolationError(Exception):
    """
    Raised when an agent attempts an action outside its contract.

    This is a programming-error / security boundary — the check happens in
    deterministic code, not in a prompt, so it cannot be bypassed by LLM output.
    """

    def __init__(self, agent: AgentRole, action: str, reason: str) -> None:
        self.agent = agent
        self.action = action
        self.reason = reason
        super().__init__(
            f"Contract violation by '{agent.value}': cannot perform '{action}' — {reason}"
        )
