"""
Unit tests for controller-mediated agent execution and state transitions (Phase 3).

Verifies the happy path (PLAN -> IMPLEMENT -> TEST -> DEPLOY -> OBSERVE -> VERIFY -> RELEASE)
and the diagnostic recovery path (TEST fail -> DIAGNOSE -> REPAIR -> VERIFY).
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


class DynamicStubLLMProvider:
    """Returns step-specific responses depending on the calling agent's prompt."""

    def __init__(self) -> None:
        self.responses: dict[str, dict] = {
            "Planner": {
                "plan_steps": [{"id": "s1", "description": "build", "maps_to_criteria": ["c1"]}],
                "risk_notes": [],
            },
            "Coder": {
                "changes_summary": "Added code",
                "files_touched": ["app/main.py"],
                "commit_message": "feat: init",
                "diff": "--- a/app/main.py\n+++ b/app/main.py\n+x = 1",
            },
            "Tester_pass": {
                "tests_written_or_used": ["test_main.py"],
                "test_command": "pytest test_main.py",
                "passed_count": 5,
                "failed_count": 0,
            },
            "Tester_fail": {
                "tests_written_or_used": ["test_main.py"],
                "test_command": "pytest test_main.py",
                "passed_count": 4,
                "failed_count": 1,
            },
            "Debugger_diagnose": {
                "root_cause_hypothesis": "Found null pointer exception",
                "confidence": "high",
                "evidence_used": ["error_log"],
            },
            "Debugger_repair": {
                "patch_summary": "Fixed null check",
                "commit_message": "fix: null check",
                "diff": "--- a/app/main.py\n+++ b/app/main.py\n+if x:",
                "originating_test_passed": True,
            },
            "Verifier": {
                "passed": True,
                "evidence_reviewed": ["tests_clean"],
                "notes": "Criteria c1 confirmed",
            },
        }
        self.test_fails = False

    async def complete(self, request: LLMRequest) -> LLMResponse:
        sys_msg = next((m.content for m in request.messages if m.role == "system"), "")
        if "Planner" in sys_msg:
            return LLMResponse(structured_output=self.responses["Planner"])
        elif "Coder" in sys_msg:
            return LLMResponse(structured_output=self.responses["Coder"])
        elif "Tester" in sys_msg:
            resp_key = "Tester_fail" if self.test_fails else "Tester_pass"
            return LLMResponse(structured_output=self.responses[resp_key])
        elif "Debugger" in sys_msg:
            # Check user content for DIAGNOSE vs REPAIR
            user_msg = next((m.content for m in request.messages if m.role == "user"), "")
            if '"state_name": "DIAGNOSE"' in user_msg:
                return LLMResponse(structured_output=self.responses["Debugger_diagnose"])
            else:
                return LLMResponse(structured_output=self.responses["Debugger_repair"])
        elif "Verifier" in sys_msg:
            return LLMResponse(structured_output=self.responses["Verifier"])

        return LLMResponse(content="ok")


@pytest.mark.asyncio
async def test_full_happy_path_lifecycle():
    store = InMemoryMissionStore()
    mission = store.create("m-happy", ["c1"])
    evaluator = TransitionEvaluator(store)
    tools = ToolRegistry()
    llm = DynamicStubLLMProvider()

    runner = LifecycleRunner(evaluator, tools, llm)

    assert mission.state is MissionState.PLAN

    # Step 1: PLAN -> IMPLEMENT
    m, out = await runner.run_step(mission.id)
    assert m.state is MissionState.IMPLEMENT
    assert out is not None
    assert out.succeeded is True

    # Step 2: IMPLEMENT -> TEST
    m, out = await runner.run_step(mission.id)
    assert m.state is MissionState.TEST
    assert out is not None

    # Step 3: TEST -> DEPLOY
    m, out = await runner.run_step(mission.id)
    assert m.state is MissionState.DEPLOY
    assert out is not None

    # Step 4: DEPLOY -> OBSERVE (controller-driven)
    m, out = await runner.run_step(mission.id)
    assert m.state is MissionState.OBSERVE
    assert out is None

    # Step 5: OBSERVE -> VERIFY (controller-driven)
    m, out = await runner.run_step(mission.id)
    assert m.state is MissionState.VERIFY
    assert out is None

    # Step 6: VERIFY -> RELEASE
    m, out = await runner.run_step(mission.id)
    assert m.state is MissionState.RELEASE
    assert out is not None

    # Mission reached terminal RELEASE
    assert m.terminal is True
    assert len(m.events) == 7  # create + 6 transitions


@pytest.mark.asyncio
async def test_test_failure_triggers_diagnose_and_repair_path():
    store = InMemoryMissionStore()
    mission = store.create("m-recovery", ["c1"])
    evaluator = TransitionEvaluator(store)
    tools = ToolRegistry()
    llm = DynamicStubLLMProvider()
    llm.test_fails = True

    runner = LifecycleRunner(evaluator, tools, llm)

    # 1. PLAN -> IMPLEMENT
    await runner.run_step(mission.id)
    # 2. IMPLEMENT -> TEST
    await runner.run_step(mission.id)

    # 3. TEST -> DIAGNOSE (due to failed_count > 0)
    m, out = await runner.run_step(mission.id)
    assert m.state is MissionState.DIAGNOSE
    assert m.recovery_attempts == 1

    # 4. DIAGNOSE -> REPAIR
    m, out = await runner.run_step(mission.id)
    assert m.state is MissionState.REPAIR

    # 5. REPAIR -> VERIFY (patch succeeds, originating test passed)
    m, out = await runner.run_step(mission.id)
    assert m.state is MissionState.VERIFY

    # 6. VERIFY -> RELEASE
    m, out = await runner.run_step(mission.id)
    assert m.state is MissionState.RELEASE
    assert m.terminal is True
