"""
Agent base layer: Agent Protocol, AgentContract, and AgentBase helper.

Source: docs/12-agent-contracts.md §Common Agent Interface
        docs/05-ai-specification.md §13 (Tool-Use Protocol)
        docs/08-security-specification.md §3 (permission enforcement in code)

Key architecture rule:
  Agents request tool use via structured ToolCallRequest.
  Agents do NOT import tool implementations directly.
  Agents do NOT call evaluator.transition() — only the controller does.
  Contract enforcement is deterministic code, not prompt wording.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from app.models.agent import (
    AgentContext,
    AgentError,
    AgentOutput,
    AgentRole,
    ContractViolationError,
)
from app.models.llm import LLMProvider
from app.tools.base import ToolRegistry


@dataclass(frozen=True)
class AgentContract:
    """
    Machine-readable contract for a single agent role.

    Controllers and tests use this to verify that agent behaviour
    stays within bounds without relying on prompt wording alone.

    Source: docs/12-agent-contracts.md
    """

    role: AgentRole
    allowed_tools: frozenset[str]
    prohibited_tools: frozenset[str]
    # States in which this agent may legitimately be invoked
    lifecycle_states: frozenset[str]
    # True → agent may only read; write/commit operations blocked
    read_only: bool = False
    # True → this agent is NOT the independent benchmark evaluator
    is_not_benchmark_evaluator: bool = True


# Canonical contracts per docs/12-agent-contracts.md
AGENT_CONTRACTS: dict[AgentRole, AgentContract] = {
    AgentRole.PLANNER: AgentContract(
        role=AgentRole.PLANNER,
        allowed_tools=frozenset({"filesystem", "git", "repo_inspect"}),
        prohibited_tools=frozenset({"shell", "docker", "http"}),
        lifecycle_states=frozenset({"PLAN"}),
        read_only=True,
    ),
    AgentRole.CODER: AgentContract(
        role=AgentRole.CODER,
        allowed_tools=frozenset({"filesystem", "git"}),
        prohibited_tools=frozenset({"shell", "docker", "http"}),
        lifecycle_states=frozenset({"IMPLEMENT"}),
        read_only=False,
    ),
    AgentRole.TESTER: AgentContract(
        role=AgentRole.TESTER,
        allowed_tools=frozenset({"filesystem", "git", "shell"}),
        prohibited_tools=frozenset({"docker", "http"}),
        lifecycle_states=frozenset({"TEST"}),
        read_only=False,
    ),
    AgentRole.DEBUGGER: AgentContract(
        role=AgentRole.DEBUGGER,
        allowed_tools=frozenset({"filesystem", "git", "shell"}),
        prohibited_tools=frozenset({"docker", "http"}),
        lifecycle_states=frozenset({"DIAGNOSE", "REPAIR"}),
        read_only=False,
    ),
    AgentRole.VERIFIER: AgentContract(
        role=AgentRole.VERIFIER,
        allowed_tools=frozenset({"filesystem", "git", "shell"}),
        prohibited_tools=frozenset({"docker", "http"}),
        lifecycle_states=frozenset({"VERIFY"}),
        read_only=True,   # Verifier is strictly read-only
        is_not_benchmark_evaluator=True,
    ),
}


@runtime_checkable
class Agent(Protocol):
    """
    Common agent interface per docs/12-agent-contracts.md.

    run() is the only public method.  Tool calls happen via ToolRegistry
    injected at construction — agents never import tool modules directly.
    """

    role: AgentRole
    contract: AgentContract

    async def run(self, context: AgentContext) -> AgentOutput:
        """Execute the agent for the given mission context."""
        ...


class AgentBase:
    """
    Helper base class that enforces the contract before delegating to _run().

    Subclasses implement _run(); AgentBase provides:
    - lifecycle state validation
    - contract-based tool prohibition checks
    - structured error capture → AgentOutput(errors=[...])
    """

    role: AgentRole

    def __init__(
        self,
        llm: LLMProvider,
        tool_registry: ToolRegistry,
    ) -> None:
        self._llm = llm
        self._tools = tool_registry
        self.contract: AgentContract = AGENT_CONTRACTS[self.role]

    # ------------------------------------------------------------------ #
    # Contract enforcement helpers                                         #
    # ------------------------------------------------------------------ #

    def assert_state(self, context: AgentContext) -> None:
        """
        Raise ContractViolationError if the agent is invoked in an unexpected state.

        This prevents a Planner being accidentally run in the REPAIR state,
        for example — a bug or adversarial input would be caught here in code.
        """
        if context.state_name not in self.contract.lifecycle_states:
            raise ContractViolationError(
                self.role,
                f"run in state {context.state_name}",
                f"agent '{self.role.value}' is only permitted in states "
                f"{sorted(self.contract.lifecycle_states)}; "
                f"current state is '{context.state_name}'",
            )

    def assert_tool_permitted(self, tool_name: str, operation: str | None = None) -> None:
        """
        Raise ContractViolationError if the agent tries to use a prohibited tool.

        Note: the ToolRegistry also enforces this via _check_permission; this
        layer catches the violation earlier, at the agent's own boundary.
        """
        if tool_name in self.contract.prohibited_tools:
            raise ContractViolationError(
                self.role,
                f"use tool '{tool_name}'",
                f"tool '{tool_name}' is prohibited for agent '{self.role.value}'",
            )
        if tool_name not in self.contract.allowed_tools:
            raise ContractViolationError(
                self.role,
                f"use tool '{tool_name}'",
                f"tool '{tool_name}' is not in the allowed list for agent "
                f"'{self.role.value}': {sorted(self.contract.allowed_tools)}",
            )
        if self.contract.read_only and operation in {"write", "commit", "rollback", "checkpoint"}:
            raise ContractViolationError(
                self.role,
                f"perform write operation '{operation}' on tool '{tool_name}'",
                f"agent '{self.role.value}' is read-only",
            )

    # ------------------------------------------------------------------ #
    # Public interface                                                      #
    # ------------------------------------------------------------------ #

    async def run(self, context: AgentContext) -> AgentOutput:
        """Enforce contract, then delegate to subclass _run()."""
        try:
            self.assert_state(context)
            return await self._run(context)
        except ContractViolationError as exc:
            return AgentOutput(
                agent=self.role,
                mission_id=context.mission_id,
                summary=f"Contract violation: {exc}",
                errors=[str(exc)],
            )
        except AgentError as exc:
            return AgentOutput(
                agent=exc.agent,
                mission_id=context.mission_id,
                summary=f"Agent error: {exc.reason}",
                errors=[exc.reason],
            )
        except Exception as exc:  # noqa: BLE001
            return AgentOutput(
                agent=self.role,
                mission_id=context.mission_id,
                summary=f"Unexpected agent error: {exc}",
                errors=[f"Unexpected: {exc}"],
            )

    async def _run(self, context: AgentContext) -> AgentOutput:
        """Subclasses implement mission-specific logic here."""
        raise NotImplementedError
