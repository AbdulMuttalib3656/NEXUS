"""
Unit tests for Agent contracts, roles, and domain models (Phase 3).
"""


from app.agents import (
    AGENT_CONTRACTS,
    Agent,
    CoderAgent,
    DebuggerAgent,
    PlannerAgent,
    TesterAgent,
    VerifierAgent,
)
from app.models.agent import (
    AgentContext,
    AgentOutput,
    AgentRole,
)
from app.models.llm import StubLLMProvider
from app.models.tool import Evidence, EvidenceKind
from app.tools.base import ToolRegistry


def test_agent_role_enum():
    roles = {r.value for r in AgentRole}
    assert roles == {"planner", "coder", "tester", "debugger", "verifier"}


def test_all_contracts_registered():
    for role in AgentRole:
        assert role in AGENT_CONTRACTS
        contract = AGENT_CONTRACTS[role]
        assert contract.role == role
        assert isinstance(contract.allowed_tools, frozenset)
        assert isinstance(contract.prohibited_tools, frozenset)
        assert isinstance(contract.lifecycle_states, frozenset)
        # Disjoint allowed vs prohibited
        assert contract.allowed_tools.isdisjoint(contract.prohibited_tools)


def test_planner_contract():
    c = AGENT_CONTRACTS[AgentRole.PLANNER]
    assert c.read_only is True
    assert "PLAN" in c.lifecycle_states
    assert "filesystem" in c.allowed_tools
    assert "git" in c.allowed_tools
    assert "repo_inspect" in c.allowed_tools
    assert "shell" in c.prohibited_tools
    assert "docker" in c.prohibited_tools


def test_coder_contract():
    c = AGENT_CONTRACTS[AgentRole.CODER]
    assert c.read_only is False
    assert "IMPLEMENT" in c.lifecycle_states
    assert "filesystem" in c.allowed_tools
    assert "git" in c.allowed_tools
    assert "shell" in c.prohibited_tools
    assert "docker" in c.prohibited_tools


def test_tester_contract():
    c = AGENT_CONTRACTS[AgentRole.TESTER]
    assert c.read_only is False
    assert "TEST" in c.lifecycle_states
    assert "shell" in c.allowed_tools
    assert "docker" in c.prohibited_tools


def test_debugger_contract():
    c = AGENT_CONTRACTS[AgentRole.DEBUGGER]
    assert c.read_only is False
    assert c.lifecycle_states == {"DIAGNOSE", "REPAIR"}
    assert "shell" in c.allowed_tools
    assert "docker" in c.prohibited_tools


def test_verifier_contract():
    c = AGENT_CONTRACTS[AgentRole.VERIFIER]
    assert c.read_only is True
    assert c.lifecycle_states == {"VERIFY"}
    assert c.is_not_benchmark_evaluator is True
    assert "shell" in c.allowed_tools
    assert "docker" in c.prohibited_tools


def test_agent_protocol_conformance():
    llm = StubLLMProvider()
    tools = ToolRegistry()

    agents = [
        PlannerAgent(llm, tools),
        CoderAgent(llm, tools),
        TesterAgent(llm, tools),
        DebuggerAgent(llm, tools),
        VerifierAgent(llm, tools),
    ]

    for agent in agents:
        assert isinstance(agent, Agent)
        assert agent.role in AgentRole
        assert agent.contract == AGENT_CONTRACTS[agent.role]


def test_agent_context_and_output_shapes():
    ctx = AgentContext(
        mission_id="m-123",
        state_name="PLAN",
        acceptance_criteria=["Criterion 1"],
        prior_evidence=[],
        mission_digest={"status": "ok"},
    )
    assert ctx.mission_id == "m-123"
    assert ctx.state_name == "PLAN"

    out = AgentOutput(
        agent=AgentRole.PLANNER,
        mission_id="m-123",
        summary="Done",
        structured_result={"key": "val"},
        evidence=[Evidence(kind=EvidenceKind.SUCCESS, payload={"key": "val"})],
    )
    assert out.succeeded is True
    assert len(out.evidence) == 1

    out_failed = AgentOutput(
        agent=AgentRole.PLANNER,
        mission_id="m-123",
        summary="Failed",
        errors=["Error occurred"],
    )
    assert out_failed.succeeded is False
