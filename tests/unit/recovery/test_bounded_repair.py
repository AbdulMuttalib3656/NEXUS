"""
Unit tests for bounded repair and recovery budget enforcement (Phase 4).

Source: docs/18-failure-recovery-specification.md §9, §11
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


class FailingRepairLLMProvider:
    """Simulates persistent repair failure (originating test always fails)."""

    def __init__(self) -> None:
        self.diagnose_count = 0

    async def complete(self, request: LLMRequest) -> LLMResponse:
        sys_msg = next((m.content for m in request.messages if m.role == "system"), "")
        if "Planner" in sys_msg:
            return LLMResponse(
                structured_output={
                    "plan_steps": [{"id": "s1", "description": "build", "maps_to_criteria": ["c1"]}],
                    "risk_notes": [],
                }
            )
        if "Coder" in sys_msg:
            return LLMResponse(
                structured_output={
                    "changes_summary": "Initial code",
                    "files_touched": ["main.py"],
                    "commit_message": "feat: code",
                    "diff": "--- a/main.py\n+++ b/main.py\n+x=1",
                }
            )
        if "Tester" in sys_msg:
            return LLMResponse(
                structured_output={
                    "tests_written_or_used": ["test_main.py"],
                    "test_command": "pytest",
                    "passed_count": 0,
                    "failed_count": 1,
                }
            )
        if "Debugger" in sys_msg:
            user_msg = next((m.content for m in request.messages if m.role == "user"), "")
            if '"state_name": "DIAGNOSE"' in user_msg:
                self.diagnose_count += 1
                return LLMResponse(
                    structured_output={
                        "root_cause_hypothesis": f"Distinct hypothesis attempt {self.diagnose_count}",
                        "confidence": "medium",
                        "evidence_used": ["log"],
                    }
                )
            else:
                # REPAIR state: repair patch applied, but test still fails!
                return LLMResponse(
                    structured_output={
                        "patch_summary": "Attempted fix",
                        "commit_message": "fix: attempt",
                        "diff": "--- a/main.py\n+++ b/main.py\n+x=2",
                        "originating_test_passed": False,
                    }
                )
        return LLMResponse(content="ok")


@pytest.mark.asyncio
async def test_recovery_budget_enforcement_max_2_attempts():
    store = InMemoryMissionStore()
    mission = store.create("m-budget-2", ["criterion 1"])
    evaluator = TransitionEvaluator(store, max_recovery_attempts=2)
    tools = ToolRegistry()
    llm = FailingRepairLLMProvider()

    runner = LifecycleRunner(evaluator, tools, llm)

    # 1. PLAN -> IMPLEMENT
    await runner.run_step(mission.id)
    # 2. IMPLEMENT -> TEST
    await runner.run_step(mission.id)
    # 3. TEST -> DIAGNOSE (recovery attempt 1)
    m, _ = await runner.run_step(mission.id)
    assert m.state is MissionState.DIAGNOSE
    assert m.recovery_attempts == 1

    # 4. DIAGNOSE -> REPAIR
    m, _ = await runner.run_step(mission.id)
    assert m.state is MissionState.REPAIR

    # 5. REPAIR fails -> DIAGNOSE (recovery attempt 2)
    m, _ = await runner.run_step(mission.id)
    assert m.state is MissionState.DIAGNOSE
    assert m.recovery_attempts == 2

    # 6. DIAGNOSE -> REPAIR
    m, _ = await runner.run_step(mission.id)
    assert m.state is MissionState.REPAIR

    # 7. REPAIR fails again -> budget of 2 exhausted!
    # Controller escalates to ROLLBACK
    m, _ = await runner.run_step(mission.id)
    assert m.state is MissionState.ROLLBACK
    assert m.terminal is True

    # Check failure records
    assert len(runner.failures) >= 2


@pytest.mark.asyncio
async def test_recovery_budget_1_attempt():
    store = InMemoryMissionStore()
    mission = store.create("m-budget-1", ["criterion 1"])
    evaluator = TransitionEvaluator(store, max_recovery_attempts=1)
    tools = ToolRegistry()
    llm = FailingRepairLLMProvider()

    runner = LifecycleRunner(evaluator, tools, llm)

    # PLAN -> IMPLEMENT -> TEST
    await runner.run_step(mission.id)
    await runner.run_step(mission.id)

    # TEST -> DIAGNOSE (recovery attempt 1)
    m, _ = await runner.run_step(mission.id)
    assert m.state is MissionState.DIAGNOSE
    assert m.recovery_attempts == 1

    # DIAGNOSE -> REPAIR
    m, _ = await runner.run_step(mission.id)
    assert m.state is MissionState.REPAIR

    # REPAIR fails -> budget of 1 already exhausted!
    m, _ = await runner.run_step(mission.id)
    assert m.state is MissionState.ROLLBACK
    assert m.terminal is True
