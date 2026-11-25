"""
Unit tests for full successful recovery cycle (Phase 4).

TEST failure -> DIAGNOSE -> REPAIR -> VERIFY -> RELEASE
Source: docs/18-failure-recovery-specification.md, docs/13-state-machine-specification.md
"""

import pytest

from app.controller.lifecycle import LifecycleRunner
from app.models.llm import LLMRequest, LLMResponse
from app.state_machine.runtime import (
    InMemoryMissionStore,
    MissionState,
    TransitionEvaluator,
)
from app.tools.base import ToolRegistry


class RecoveringLLMProvider:
    """Simulates an initial test failure followed by successful diagnosis and repair."""

    async def complete(self, request: LLMRequest) -> LLMResponse:
        sys_msg = next((m.content for m in request.messages if m.role == "system"), "")
        if "Planner" in sys_msg:
            return LLMResponse(structured_output={"plan_steps": [{"id": "s1", "description": "build", "maps_to_criteria": ["c1"]}]})
        if "Coder" in sys_msg:
            return LLMResponse(structured_output={"changes_summary": "v1", "files_touched": ["app.py"], "commit_message": "feat", "diff": "+def run(): pass"})
        if "Tester" in sys_msg:
            # First test run fails
            return LLMResponse(
                structured_output={
                    "tests_written_or_used": ["test_app.py"],
                    "test_command": "pytest test_app.py",
                    "passed_count": 0,
                    "failed_count": 1,
                    "test_results": {"error": "AssertionError: expected 1 got None"},
                }
            )
        if "Debugger" in sys_msg:
            user_msg = next((m.content for m in request.messages if m.role == "user"), "")
            if '"state_name": "DIAGNOSE"' in user_msg:
                return LLMResponse(
                    structured_output={
                        "root_cause_hypothesis": "Function returns None instead of 1",
                        "confidence": "high",
                        "evidence_used": ["test output"],
                    }
                )
            else:
                # REPAIR state: patch succeeds!
                return LLMResponse(
                    structured_output={
                        "patch_summary": "Return 1 from run()",
                        "commit_message": "fix: return 1",
                        "diff": "-def run(): pass\n+def run(): return 1",
                        "originating_test_passed": True,
                    }
                )
        if "Verifier" in sys_msg:
            return LLMResponse(
                structured_output={
                    "passed": True,
                    "evidence_reviewed": ["originating test passed", "full suite clean"],
                    "notes": "Criteria c1 satisfied",
                }
            )
        return LLMResponse(content="ok")


@pytest.mark.asyncio
async def test_successful_recovery_flow():
    store = InMemoryMissionStore()
    mission = store.create("m-rec-flow", ["c1"])
    evaluator = TransitionEvaluator(store, max_recovery_attempts=3)
    tools = ToolRegistry()
    llm = RecoveringLLMProvider()

    runner = LifecycleRunner(evaluator, tools, llm)

    # 1. PLAN -> IMPLEMENT
    m, _ = await runner.run_step(mission.id)
    assert m.state is MissionState.IMPLEMENT

    # 2. IMPLEMENT -> TEST
    m, _ = await runner.run_step(mission.id)
    assert m.state is MissionState.TEST

    # 3. TEST -> DIAGNOSE (due to failed_count=1)
    m, out = await runner.run_step(mission.id)
    assert m.state is MissionState.DIAGNOSE
    assert m.recovery_attempts == 1

    # 4. DIAGNOSE -> REPAIR (hypothesis accepted)
    m, out = await runner.run_step(mission.id)
    assert m.state is MissionState.REPAIR
    assert out.evidence[0].payload["root_cause_hypothesis"] != ""

    # 5. REPAIR -> VERIFY (originating test passed)
    m, out = await runner.run_step(mission.id)
    assert m.state is MissionState.VERIFY

    # 6. VERIFY -> RELEASE
    m, out = await runner.run_step(mission.id)
    assert m.state is MissionState.RELEASE
    assert m.terminal is True

    # Reconstruct from events and verify integrity
    rebuilt = store.reconstruct(mission.id)
    assert rebuilt.state is MissionState.RELEASE
    assert rebuilt.recovery_attempts == 1
    assert len(rebuilt.events) == 7
