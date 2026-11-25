"""
Unit tests for terminal failure states and explainability (Phase 4).

Source: docs/ARCHITECTURE.md §11
"""

import pytest

from app.controller.lifecycle import LifecycleRunner
from app.models.llm import LLMRequest, LLMResponse, StubLLMProvider
from app.state_machine.runtime import (
    InMemoryMissionStore,
    MissionState,
    TransitionError,
    TransitionEvaluator,
)
from app.tools.base import ToolRegistry


@pytest.mark.asyncio
async def test_planning_failure_routes_to_failed():
    store = InMemoryMissionStore()
    mission = store.create("m-fail-plan", ["impossible requirement"])
    evaluator = TransitionEvaluator(store)
    tools = ToolRegistry()

    # Planner returns empty/invalid steps
    llm = StubLLMProvider(LLMResponse(structured_output={"plan_steps": []}))
    runner = LifecycleRunner(evaluator, tools, llm)

    m, out = await runner.run_step(mission.id)
    assert m.state is MissionState.FAILED
    assert m.terminal is True
    assert "No valid plan_steps" in str(m.events[-1].evidence)


@pytest.mark.asyncio
async def test_implement_failure_goes_to_diagnose_then_fails_when_budget_spent():
    store = InMemoryMissionStore()
    mission = store.create("m-fail-impl", ["c1"])
    evaluator = TransitionEvaluator(store)
    tools = ToolRegistry()

    class FailImplProvider:
        async def complete(self, request: LLMRequest) -> LLMResponse:
            sys_msg = next((m.content for m in request.messages if m.role == "system"), "")
            if "Planner" in sys_msg:
                return LLMResponse(structured_output={"plan_steps": [{"id": "s1", "description": "d", "maps_to_criteria": ["c1"]}]})
            # Coder returns no diff / commit
            return LLMResponse(structured_output={"diff": "", "commit_message": ""})

    runner = LifecycleRunner(evaluator, tools, FailImplProvider())

    # PLAN -> IMPLEMENT
    await runner.run_step(mission.id)
    # A failed first implementation is handed to the debugger, not abandoned
    m, _ = await runner.run_step(mission.id)
    assert m.state is MissionState.DIAGNOSE
    assert m.recovery_attempts == 1

    # With the recovery budget already spent, the same failure is terminal
    store2 = InMemoryMissionStore()
    m2 = store2.create("m-fail-impl-2", ["c1"])
    runner2 = LifecycleRunner(TransitionEvaluator(store2), tools, FailImplProvider())
    await runner2.run_step(m2.id)
    m2.recovery_attempts = runner2.evaluator.max_recovery_attempts
    m2, _ = await runner2.run_step(m2.id)
    assert m2.state is MissionState.FAILED
    assert m2.terminal is True


@pytest.mark.asyncio
async def test_diagnose_failure_routes_to_failed():
    store = InMemoryMissionStore()
    mission = store.create("m-fail-diag", ["c1"])
    evaluator = TransitionEvaluator(store)
    tools = ToolRegistry()

    class FailDiagProvider:
        async def complete(self, request: LLMRequest) -> LLMResponse:
            sys_msg = next((m.content for m in request.messages if m.role == "system"), "")
            if "Planner" in sys_msg:
                return LLMResponse(structured_output={"plan_steps": [{"id": "s1", "description": "d", "maps_to_criteria": ["c1"]}]})
            if "Coder" in sys_msg:
                return LLMResponse(structured_output={"changes_summary": "c", "files_touched": ["a.py"], "commit_message": "cm", "diff": "+a"})
            if "Tester" in sys_msg:
                return LLMResponse(structured_output={"tests_written_or_used": ["t"], "test_command": "pytest", "passed_count": 0, "failed_count": 1})
            # Debugger cannot produce a hypothesis (non-reproducible failure)
            return LLMResponse(structured_output={"root_cause_hypothesis": ""})

    runner = LifecycleRunner(evaluator, tools, FailDiagProvider())

    # PLAN -> IMPLEMENT -> TEST
    await runner.run_step(mission.id)
    await runner.run_step(mission.id)
    # TEST -> DIAGNOSE
    await runner.run_step(mission.id)

    # DIAGNOSE fails -> FAILED!
    m, _ = await runner.run_step(mission.id)
    assert m.state is MissionState.FAILED
    assert m.terminal is True


@pytest.mark.asyncio
async def test_user_cancellation_from_active_states():
    store = InMemoryMissionStore()
    mission = store.create("m-cancel", ["c1"])
    evaluator = TransitionEvaluator(store)
    tools = ToolRegistry()
    runner = LifecycleRunner(evaluator, tools, StubLLMProvider())

    # Cancel while in PLAN
    cancelled_mission = runner.cancel_mission(mission.id, reason="User triggered stop button")
    assert cancelled_mission.state is MissionState.CANCELLED
    assert cancelled_mission.terminal is True

    # Further transitions rejected
    with pytest.raises(TransitionError):
        await runner.run_step(mission.id)
