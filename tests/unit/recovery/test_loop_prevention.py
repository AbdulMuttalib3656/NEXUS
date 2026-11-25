"""
Unit tests for anti-loop protection via repeated-hypothesis escalation (Phase 4).

Source: docs/18-failure-recovery-specification.md §11
"If the Debugger produces the same root-cause hypothesis twice in a row,
the mission escalates directly to ROLLBACK regardless of remaining budget."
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


class RepeatedHypothesisLLMProvider:
    """Returns the same hypothesis on repeated DIAGNOSE invocations."""

    def __init__(self, hypo_text: str = "Null pointer in calculation") -> None:
        self.hypo_text = hypo_text
        self.call_count = 0

    async def complete(self, request: LLMRequest) -> LLMResponse:
        sys_msg = next((m.content for m in request.messages if m.role == "system"), "")
        if "Planner" in sys_msg:
            return LLMResponse(
                structured_output={"plan_steps": [{"id": "s1", "description": "p", "maps_to_criteria": ["c1"]}]}
            )
        if "Coder" in sys_msg:
            return LLMResponse(
                structured_output={
                    "changes_summary": "patch",
                    "files_touched": ["a.py"],
                    "commit_message": "feat",
                    "diff": "+x",
                }
            )
        if "Tester" in sys_msg:
            return LLMResponse(
                structured_output={
                    "tests_written_or_used": ["t.py"],
                    "test_command": "pytest",
                    "passed_count": 0,
                    "failed_count": 1,
                }
            )
        if "Debugger" in sys_msg:
            user_msg = next((m.content for m in request.messages if m.role == "user"), "")
            if '"state_name": "DIAGNOSE"' in user_msg:
                self.call_count += 1
                # Slightly varied whitespace/case on second call to test normalization
                text = f"  {self.hypo_text.upper()}  " if self.call_count > 1 else self.hypo_text
                return LLMResponse(
                    structured_output={
                        "root_cause_hypothesis": text,
                        "confidence": "high",
                        "evidence_used": ["log"],
                    }
                )
            else:
                return LLMResponse(
                    structured_output={
                        "patch_summary": "attempt",
                        "commit_message": "fix",
                        "diff": "+fix",
                        "originating_test_passed": False,
                    }
                )
        return LLMResponse(content="ok")


@pytest.mark.asyncio
async def test_anti_loop_escalates_to_rollback_on_duplicate_hypothesis():
    store = InMemoryMissionStore()
    mission = store.create("m-anti-loop", ["c1"])
    # Generous budget of 5 attempts
    evaluator = TransitionEvaluator(store, max_recovery_attempts=5)
    tools = ToolRegistry()
    llm = RepeatedHypothesisLLMProvider(hypo_text="Unchecked index in array access")

    runner = LifecycleRunner(evaluator, tools, llm)

    # 1. PLAN -> IMPLEMENT -> TEST
    await runner.run_step(mission.id)
    await runner.run_step(mission.id)

    # 2. TEST -> DIAGNOSE (attempt 1)
    m, _ = await runner.run_step(mission.id)
    assert m.state is MissionState.DIAGNOSE
    assert m.recovery_attempts == 1

    # 3. DIAGNOSE -> REPAIR (first hypothesis accepted)
    m, _ = await runner.run_step(mission.id)
    assert m.state is MissionState.REPAIR

    # 4. REPAIR fails -> DIAGNOSE (attempt 2)
    m, _ = await runner.run_step(mission.id)
    assert m.state is MissionState.DIAGNOSE
    assert m.recovery_attempts == 2

    # 5. DIAGNOSE produces duplicate hypothesis!
    # Anti-loop policy MUST escalate directly to ROLLBACK (budget of 5 has 3 remaining!)
    m, _ = await runner.run_step(mission.id)
    assert m.state is MissionState.ROLLBACK
    assert m.terminal is True

    # Last event confirms repeated_hypothesis reason
    last_event = m.events[-1]
    assert "repeated_hypothesis" in last_event.evidence.get("payload", {}).get("reason", "")
