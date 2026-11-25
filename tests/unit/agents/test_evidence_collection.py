"""
Unit tests for structured evidence generation by all five agents (Phase 3).

Ensures that textual claims are rejected and structured Evidence is mandatory.
"""

import pytest

from app.agents import (
    CoderAgent,
    DebuggerAgent,
    PlannerAgent,
    TesterAgent,
    VerifierAgent,
)
from app.models.agent import AgentContext
from app.models.llm import LLMResponse, StubLLMProvider
from app.models.tool import EvidenceKind
from app.tools.base import ToolRegistry


@pytest.mark.asyncio
async def test_planner_structured_evidence():
    llm = StubLLMProvider(
        LLMResponse(
            structured_output={
                "plan_steps": [{"id": "s1", "description": "setup", "maps_to_criteria": ["c1"]}],
                "risk_notes": ["dependency on venv"],
            }
        )
    )
    tools = ToolRegistry()
    planner = PlannerAgent(llm, tools)

    ctx = AgentContext(
        mission_id="m-test",
        state_name="PLAN",
        acceptance_criteria=["c1"],
    )
    out = await planner.run(ctx)
    assert out.succeeded is True
    assert len(out.evidence) == 1
    assert out.evidence[0].kind is EvidenceKind.SUCCESS
    assert "plan_steps" in out.evidence[0].payload


@pytest.mark.asyncio
async def test_planner_textual_claim_rejected_without_steps():
    llm = StubLLMProvider(
        LLMResponse(
            content="I have analyzed everything and it is complete and ready!",
            structured_output={},
        )
    )
    tools = ToolRegistry()
    planner = PlannerAgent(llm, tools)

    ctx = AgentContext(
        mission_id="m-test",
        state_name="PLAN",
        acceptance_criteria=["c1"],
    )
    out = await planner.run(ctx)
    assert out.succeeded is False
    assert any("No valid plan_steps" in err for err in out.errors)


@pytest.mark.asyncio
async def test_coder_structured_evidence():
    llm = StubLLMProvider(
        LLMResponse(
            structured_output={
                "changes_summary": "Added feature",
                "files_touched": ["app/main.py"],
                "commit_message": "feat: add main",
                "diff": "--- a/app/main.py\n+++ b/app/main.py\n@@ -0,0 +1 @@\n+print(1)",
            }
        )
    )
    tools = ToolRegistry()
    coder = CoderAgent(llm, tools)

    ctx = AgentContext(
        mission_id="m-test",
        state_name="IMPLEMENT",
        acceptance_criteria=["c1"],
    )
    out = await coder.run(ctx)
    assert out.succeeded is True
    assert len(out.evidence) == 1
    assert out.evidence[0].kind is EvidenceKind.GIT_COMMIT
    assert out.evidence[0].payload["diff"] != ""


@pytest.mark.asyncio
async def test_tester_structured_evidence_pass_and_fail():
    tools = ToolRegistry()
    ctx = AgentContext(
        mission_id="m-test",
        state_name="TEST",
        acceptance_criteria=["c1"],
    )

    # Pass case
    llm_pass = StubLLMProvider(
        LLMResponse(
            structured_output={
                "tests_written_or_used": ["test_sample.py"],
                "test_command": "pytest test_sample.py",
                "passed_count": 3,
                "failed_count": 0,
            }
        )
    )
    tester_pass = TesterAgent(llm_pass, tools)
    out_pass = await tester_pass.run(ctx)
    assert out_pass.succeeded is True
    assert out_pass.evidence[0].kind is EvidenceKind.TEST_PASS
    assert out_pass.evidence[0].payload["failed_count"] == 0

    # Fail case
    llm_fail = StubLLMProvider(
        LLMResponse(
            structured_output={
                "tests_written_or_used": ["test_sample.py"],
                "test_command": "pytest test_sample.py",
                "passed_count": 2,
                "failed_count": 1,
            }
        )
    )
    tester_fail = TesterAgent(llm_fail, tools)
    out_fail = await tester_fail.run(ctx)
    assert out_fail.succeeded is True
    assert out_fail.evidence[0].kind is EvidenceKind.TEST_FAIL
    assert out_fail.evidence[0].payload["failed_count"] == 1


@pytest.mark.asyncio
async def test_debugger_structured_evidence():
    tools = ToolRegistry()

    # DIAGNOSE case
    llm_diag = StubLLMProvider(
        LLMResponse(
            structured_output={
                "root_cause_hypothesis": "Off-by-one error in loop index",
                "confidence": "high",
                "evidence_used": ["traceback line 42"],
            }
        )
    )
    debugger = DebuggerAgent(llm_diag, tools)
    ctx_diag = AgentContext(
        mission_id="m-test",
        state_name="DIAGNOSE",
        acceptance_criteria=["c1"],
    )
    out_diag = await debugger.run(ctx_diag)
    assert out_diag.succeeded is True
    assert out_diag.evidence[0].kind is EvidenceKind.SUCCESS
    assert "root_cause_hypothesis" in out_diag.evidence[0].payload

    # REPAIR case
    llm_repair = StubLLMProvider(
        LLMResponse(
            structured_output={
                "patch_summary": "Fixed indexing logic",
                "commit_message": "fix: indexing",
                "diff": "--- a\n+++ b",
                "originating_test_passed": True,
            }
        )
    )
    debugger_repair = DebuggerAgent(llm_repair, tools)
    ctx_repair = AgentContext(
        mission_id="m-test",
        state_name="REPAIR",
        acceptance_criteria=["c1"],
    )
    out_repair = await debugger_repair.run(ctx_repair)
    assert out_repair.succeeded is True
    assert out_repair.evidence[0].kind is EvidenceKind.TEST_PASS
    assert out_repair.evidence[0].payload["originating_test_passed"] is True


@pytest.mark.asyncio
async def test_verifier_structured_evidence():
    tools = ToolRegistry()
    ctx = AgentContext(
        mission_id="m-test",
        state_name="VERIFY",
        acceptance_criteria=["c1"],
    )

    llm = StubLLMProvider(
        LLMResponse(
            structured_output={
                "passed": True,
                "evidence_reviewed": ["test_pass_summary"],
                "notes": "Verified all acceptance criteria",
            }
        )
    )
    verifier = VerifierAgent(llm, tools)
    out = await verifier.run(ctx)
    assert out.succeeded is True
    assert out.evidence[0].kind is EvidenceKind.TEST_PASS
    assert out.evidence[0].payload["passed"] is True
