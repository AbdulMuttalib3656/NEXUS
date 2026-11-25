"""Phase 6 baseline execution and parity tests."""

import pytest

from app.benchmark.baselines import BaselineBenchmarkRunner
from app.benchmark.loader import load_task
from app.benchmark.runner import BenchmarkRunner
from app.benchmark.stub_llm import StateAwareStubLLM
from app.models.benchmark import CONDITION_CONFIGS, ExperimentCondition
from app.state_machine.runtime import MissionState
from app.tools.base import ToolRegistry


def _runner() -> BaselineBenchmarkRunner:
    return BaselineBenchmarkRunner(
        llm=StateAwareStubLLM(),
        tools=ToolRegistry(),
        max_steps_per_mission=15,
    )


@pytest.mark.asyncio
@pytest.mark.integration
@pytest.mark.parametrize("condition", [ExperimentCondition.CONDITION_A, ExperimentCondition.CONDITION_B])
async def test_baseline_completes_happy_path_and_uses_independent_evaluator(condition):
    task = load_task("v1_feat_01")
    mission, evaluation, failures = await _runner().run_mission(
        task,
        condition=condition,
        mock_hidden_pass=True,
    )

    assert not failures
    assert mission.state is MissionState.RELEASE
    assert evaluation.condition == condition.value
    assert evaluation.passed is True


def test_condition_configs_record_only_orchestration_as_different():
    condition_a = CONDITION_CONFIGS[ExperimentCondition.CONDITION_A].to_dict()
    condition_b = CONDITION_CONFIGS[ExperimentCondition.CONDITION_B].to_dict()
    condition_c = CONDITION_CONFIGS[ExperimentCondition.CONDITION_C].to_dict()

    assert condition_a["controls"] == condition_b["controls"] == condition_c["controls"]
    assert condition_a["explicit_state_machine"] is False
    assert condition_b["role_count"] == condition_c["role_count"] == 5
    assert condition_c["explicit_state_machine"] is True


@pytest.mark.asyncio
@pytest.mark.integration
async def test_unified_runner_dispatches_baselines_and_records_configuration():
    task = load_task("v1_feat_01")
    runner = BenchmarkRunner(llm=StateAwareStubLLM(), tools=ToolRegistry())

    summary = await runner.run_campaign(
        tasks=[task],
        condition=ExperimentCondition.CONDITION_B,
        campaign_name="phase6-condition-b",
        mock_hidden_pass=True,
    )

    assert summary.condition == ExperimentCondition.CONDITION_B.value
    assert summary.configuration["label"] == "loosely_coordinated_multi_agent"
    assert summary.configuration["max_steps_per_mission"] == 15
    assert summary.total_missions_attempted == 1
    assert summary.evaluations[0].condition == ExperimentCondition.CONDITION_B.value