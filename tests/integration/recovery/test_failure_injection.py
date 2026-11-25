"""
Integration tests for failure injection across phase boundaries (Phase 4).

Tests:
- Injected test failure
- Injected deployment failure (DEPLOY -> DIAGNOSE)
- Injected observation failure (OBSERVE -> DIAGNOSE)
- Injected regression failure (VERIFY -> DIAGNOSE)

Source: docs/09-testing-plan.md §9–10, docs/18-failure-recovery-specification.md
"""

import pytest

from app.controller.lifecycle import LifecycleRunner
from app.models.failure import FailureCategory
from app.models.llm import LLMRequest, LLMResponse
from app.state_machine.runtime import (
    InMemoryMissionStore,
    MissionState,
    TransitionEvaluator,
)
from app.tools.base import ToolRegistry


class RobustRecoveryLLMProvider:
    """Provides valid responses for all agents when recovery is requested."""

    def __init__(self) -> None:
        self.diagnose_calls = 0

    async def complete(self, request: LLMRequest) -> LLMResponse:
        sys_msg = next((m.content for m in request.messages if m.role == "system"), "")
        if "Planner" in sys_msg:
            return LLMResponse(
                structured_output={"plan_steps": [{"id": "s1", "description": "build", "maps_to_criteria": ["c1"]}]}
            )
        if "Coder" in sys_msg:
            return LLMResponse(
                structured_output={
                    "changes_summary": "Initial code",
                    "files_touched": ["app.py"],
                    "commit_message": "feat: initial",
                    "diff": "+code",
                }
            )
        if "Tester" in sys_msg:
            return LLMResponse(
                structured_output={
                    "tests_written_or_used": ["test_app.py"],
                    "test_command": "pytest",
                    "passed_count": 3,
                    "failed_count": 0,
                }
            )
        if "Debugger" in sys_msg:
            user_msg = next((m.content for m in request.messages if m.role == "user"), "")
            if '"state_name": "DIAGNOSE"' in user_msg:
                self.diagnose_calls += 1
                return LLMResponse(
                    structured_output={
                        "root_cause_hypothesis": f"Hypothesis for phase boundary issue #{self.diagnose_calls}",
                        "confidence": "high",
                        "evidence_used": ["boundary logs"],
                    }
                )
            else:
                return LLMResponse(
                    structured_output={
                        "patch_summary": "Boundary repair patch",
                        "commit_message": "fix: boundary issue",
                        "diff": "+boundary_fix",
                        "originating_test_passed": True,
                    }
                )
        if "Verifier" in sys_msg:
            return LLMResponse(
                structured_output={
                    "passed": True,
                    "evidence_reviewed": ["boundary test results"],
                    "notes": "Verified successfully",
                }
            )
        return LLMResponse(content="ok")


@pytest.mark.asyncio
async def test_injected_deployment_failure_recovery():
    store = InMemoryMissionStore()
    mission = store.create("m-inj-deploy", ["c1"])
    evaluator = TransitionEvaluator(store, max_recovery_attempts=3)
    tools = ToolRegistry()
    llm = RobustRecoveryLLMProvider()

    runner = LifecycleRunner(evaluator, tools, llm)
    # Inject deployment failure
    runner.simulate_deploy_failure = True

    # 1. PLAN -> IMPLEMENT -> TEST
    await runner.run_step(mission.id)
    await runner.run_step(mission.id)

    # 2. TEST -> DEPLOY (tests pass)
    m, _ = await runner.run_step(mission.id)
    assert m.state is MissionState.DEPLOY

    # 3. DEPLOY -> Injected failure occurs -> DIAGNOSE!
    m, _ = await runner.run_step(mission.id)
    assert m.state is MissionState.DIAGNOSE
    assert m.recovery_attempts == 1

    # Check failure record category
    deploy_failures = [f for f in runner.failures if f.category is FailureCategory.DEPLOYMENT]
    assert len(deploy_failures) == 1

    # 4. Turn off simulated failure so subsequent recovery succeeds
    runner.simulate_deploy_failure = False

    # 5. DIAGNOSE -> REPAIR
    m, _ = await runner.run_step(mission.id)
    assert m.state is MissionState.REPAIR

    # 6. REPAIR -> VERIFY
    m, _ = await runner.run_step(mission.id)
    assert m.state is MissionState.VERIFY

    # 7. VERIFY -> RELEASE
    m, _ = await runner.run_step(mission.id)
    assert m.state is MissionState.RELEASE
    assert m.terminal is True


@pytest.mark.asyncio
async def test_injected_observation_failure_recovery():
    store = InMemoryMissionStore()
    mission = store.create("m-inj-observe", ["c1"])
    evaluator = TransitionEvaluator(store, max_recovery_attempts=3)
    tools = ToolRegistry()
    llm = RobustRecoveryLLMProvider()

    runner = LifecycleRunner(evaluator, tools, llm)
    runner.simulate_observe_failure = True

    # PLAN -> IMPLEMENT -> TEST -> DEPLOY -> OBSERVE
    await runner.run_step(mission.id)
    await runner.run_step(mission.id)
    await runner.run_step(mission.id)
    await runner.run_step(mission.id)
    assert mission.state is MissionState.OBSERVE

    # Injected observation failure triggers transition to DIAGNOSE!
    m, _ = await runner.run_step(mission.id)
    assert m.state is MissionState.DIAGNOSE
    assert m.recovery_attempts == 1

    obs_failures = [f for f in runner.failures if f.category is FailureCategory.OBSERVATION]
    assert len(obs_failures) == 1

    # Recover
    runner.simulate_observe_failure = False
    await runner.run_step(mission.id)  # REPAIR
    await runner.run_step(mission.id)  # VERIFY
    await runner.run_step(mission.id)  # RELEASE
    assert m.state is MissionState.RELEASE


@pytest.mark.asyncio
async def test_injected_regression_failure_caught_by_verifier():
    store = InMemoryMissionStore()
    mission = store.create("m-inj-regression", ["c1"])
    evaluator = TransitionEvaluator(store, max_recovery_attempts=3)
    tools = ToolRegistry()
    llm = RobustRecoveryLLMProvider()

    runner = LifecycleRunner(evaluator, tools, llm)

    # PLAN -> IMPLEMENT -> TEST -> DEPLOY -> OBSERVE -> VERIFY
    await runner.run_step(mission.id)
    await runner.run_step(mission.id)
    await runner.run_step(mission.id)
    await runner.run_step(mission.id)
    await runner.run_step(mission.id)
    assert mission.state is MissionState.VERIFY

    # Inject regression: Verifier's independent full test suite fails
    runner.simulate_regression_failure = True
    m, _ = await runner.run_step(mission.id)
    assert m.state is MissionState.DIAGNOSE
    assert m.recovery_attempts == 1

    # Remove injection and proceed with repair and verification
    runner.simulate_regression_failure = False
    await runner.run_step(mission.id)  # REPAIR
    await runner.run_step(mission.id)  # VERIFY
    m, _ = await runner.run_step(mission.id)  # RELEASE
    assert m.state is MissionState.RELEASE
    assert m.terminal is True
