"""
V1 campaign integration tests (Phase 5).

Source: docs/15-benchmark-specification.md, docs/09-testing-plan.md §13,
        docs/17-evaluation-metrics.md §False-Release Rate
"""

from __future__ import annotations

import pytest

from app.benchmark.evaluator import IndependentEvaluator
from app.benchmark.loader import load_all_tasks
from app.benchmark.runner import (
    FALSE_RELEASE_INJECTION_TASK_ID,
    V1BenchmarkRunner,
    build_false_release_injection_task,
)
from app.benchmark.stub_llm import StateAwareStubLLM
from app.evaluation.metrics import calculate_false_release_rate
from app.state_machine.runtime import MissionState
from app.tools.base import ToolRegistry


def _runner() -> V1BenchmarkRunner:
    return V1BenchmarkRunner(
        llm=StateAwareStubLLM(),
        tools=ToolRegistry(),
        evaluator=IndependentEvaluator(),
        max_steps_per_mission=20,
        max_recovery_attempts=3,
    )


@pytest.mark.asyncio
@pytest.mark.integration
async def test_false_release_injection_detects_divergence():
    """
    Agent-visible path reaches RELEASE; hidden expected_results are fail.
    Independent Evaluator must flag divergence so false-release rate is measurable.
    """
    runner = _runner()
    task = build_false_release_injection_task()
    mission, evaluation, _failures = await runner.run_mission(task)

    assert task.task_id == FALSE_RELEASE_INJECTION_TASK_ID
    assert "hidden_acceptance_tests" not in task.to_agent_dict()
    assert mission.state is MissionState.RELEASE
    assert evaluation.passed is False
    assert evaluation.divergence_detected is True
    assert evaluation.mission_state == MissionState.RELEASE.value

    rate = calculate_false_release_rate([mission], [evaluation])
    assert rate == 1.0


@pytest.mark.asyncio
@pytest.mark.integration
async def test_v1_campaign_one_evaluation_per_task():
    tasks = load_all_tasks()
    assert len(tasks) == 18

    runner = _runner()
    summary = await runner.run_campaign(
        tasks=tasks,
        campaign_name="v1_integration_corpus",
        repo_path=None,
        mock_hidden_pass=None,
    )

    assert summary.total_missions_attempted == 18
    assert len(summary.evaluations) == 18
    assert len(summary.mission_snapshots) == 18
    assert {e.task_id for e in summary.evaluations} == {t.task_id for t in tasks}

    for snap, ev in zip(summary.mission_snapshots, summary.evaluations):
        assert snap["mission_id"] == ev.mission_id
        assert ev.mission_state == snap["terminal_state"]

    assert summary.metrics["total_missions_attempted"] == 18
    assert "end_to_end_success_rate" in summary.metrics
    assert "false_release_rate" in summary.metrics
    assert FALSE_RELEASE_INJECTION_TASK_ID not in {e.task_id for e in summary.evaluations}
