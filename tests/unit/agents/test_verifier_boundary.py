"""
Unit tests verifying the Verifier agent's boundary, isolation, and read-only contract (Phase 3).

Cross-references:
- docs/12-agent-contracts.md §Verifier (Audit Correction D-014)
- docs/08-security-specification.md §Hidden Evaluator Isolation
"""

import pytest

from app.agents import AGENT_CONTRACTS, VerifierAgent
from app.models.agent import AgentContext, AgentRole, ContractViolationError
from app.models.llm import StubLLMProvider
from app.tools.base import ToolRegistry


def test_verifier_contract_is_not_benchmark_evaluator():
    contract = AGENT_CONTRACTS[AgentRole.VERIFIER]
    assert contract.read_only is True
    assert contract.is_not_benchmark_evaluator is True
    assert "VERIFY" in contract.lifecycle_states
    assert "docker" in contract.prohibited_tools
    assert "http" in contract.prohibited_tools


def test_verifier_cannot_modify_code_or_commit():
    verifier = VerifierAgent(StubLLMProvider(), ToolRegistry())
    for op in ["write", "commit", "rollback"]:
        with pytest.raises(ContractViolationError) as exc:
            verifier.assert_tool_permitted("filesystem", operation=op)
        assert "read-only" in str(exc.value)


def test_hidden_tests_not_accessible_to_verifier():
    """Verifier context only contains public acceptance_criteria, never hidden tests."""
    ctx = AgentContext(
        mission_id="m-benchmark-01",
        state_name="VERIFY",
        acceptance_criteria=["Public criterion 1: fast response"],
        prior_evidence=[],
        mission_digest={},
    )
    # Ensure no hidden acceptance tests attribute or leak in AgentContext
    assert not hasattr(ctx, "hidden_acceptance_tests")
    assert "hidden_acceptance_tests" not in ctx.mission_digest
