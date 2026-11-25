"""
Unit tests for agent tool permissions and contract enforcement (Phase 3).
"""

import pytest

from app.agents import (
    CoderAgent,
    DebuggerAgent,
    PlannerAgent,
    TesterAgent,
    VerifierAgent,
)
from app.models.agent import (
    AgentContext,
    ContractViolationError,
)
from app.models.llm import StubLLMProvider
from app.models.tool import ToolInput
from app.tools.base import ToolRegistry


@pytest.fixture
def agent_suite():
    llm = StubLLMProvider()
    tools = ToolRegistry()
    return {
        "planner": PlannerAgent(llm, tools),
        "coder": CoderAgent(llm, tools),
        "tester": TesterAgent(llm, tools),
        "debugger": DebuggerAgent(llm, tools),
        "verifier": VerifierAgent(llm, tools),
    }


def test_planner_cannot_use_prohibited_tools(agent_suite):
    planner = agent_suite["planner"]
    for tool in ["shell", "docker", "http"]:
        with pytest.raises(ContractViolationError) as exc:
            planner.assert_tool_permitted(tool)
        assert "prohibited" in str(exc.value)


def test_planner_read_only_violation(agent_suite):
    planner = agent_suite["planner"]
    for op in ["write", "commit", "rollback"]:
        with pytest.raises(ContractViolationError) as exc:
            planner.assert_tool_permitted("filesystem", operation=op)
        assert "read-only" in str(exc.value)


def test_coder_cannot_use_shell_or_docker(agent_suite):
    coder = agent_suite["coder"]
    for tool in ["shell", "docker", "http"]:
        with pytest.raises(ContractViolationError) as exc:
            coder.assert_tool_permitted(tool)
        assert "prohibited" in str(exc.value)


def test_coder_allowed_filesystem_write_and_git(agent_suite):
    coder = agent_suite["coder"]
    # Should not raise
    coder.assert_tool_permitted("filesystem", operation="write")
    coder.assert_tool_permitted("git", operation="commit")


def test_tester_cannot_use_docker(agent_suite):
    tester = agent_suite["tester"]
    with pytest.raises(ContractViolationError):
        tester.assert_tool_permitted("docker")


def test_debugger_cannot_use_direct_rollback(agent_suite):
    debugger = agent_suite["debugger"]
    # Directly test ToolRegistry permission check for rollback
    tools = ToolRegistry()
    inp = ToolInput(
        arguments={"checkpoint_id": "cp-1"},
        requesting_agent="debugger",
        mission_id="m-test",
    )
    # Rollback must be denied for non-controller
    allowed, reason = tools.call.__globals__["_check_permission"](
        "debugger", "git", operation="rollback"
    )
    assert allowed is False
    assert "controller" in reason


def test_verifier_read_only_enforcement(agent_suite):
    verifier = agent_suite["verifier"]
    for op in ["write", "commit", "rollback"]:
        with pytest.raises(ContractViolationError) as exc:
            verifier.assert_tool_permitted("filesystem", operation=op)
        assert "read-only" in str(exc.value)


@pytest.mark.asyncio
async def test_agent_invoked_in_unauthorized_state_returns_error(agent_suite):
    planner = agent_suite["planner"]
    # Planner invoked in IMPLEMENT state
    ctx = AgentContext(
        mission_id="m-test",
        state_name="IMPLEMENT",
        acceptance_criteria=["Criterion 1"],
    )
    output = await planner.run(ctx)
    assert output.succeeded is False
    assert any("Contract violation" in e for e in output.errors)
