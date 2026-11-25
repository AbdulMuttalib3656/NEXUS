"""Phase 7 fully-crossed campaign tests."""

import json

import pytest

from app.benchmark.loader import load_task
from app.benchmark.stub_llm import StateAwareStubLLM
from app.benchmark.v2 import V2BenchmarkRunner
from app.tools.base import ToolRegistry


@pytest.mark.asyncio
@pytest.mark.integration
async def test_v2_runs_each_task_under_all_conditions_and_repetitions(tmp_path):
    task = load_task("v1_feat_01")
    result = await V2BenchmarkRunner(
        llm=StateAwareStubLLM(),
        tools=ToolRegistry(),
        repetitions=2,
    ).run_campaign(tasks=[task], mock_hidden_pass=True)

    assert len(result.trajectories) == 6
    assert {row["condition"] for row in result.trajectories} == {
        "condition_a",
        "condition_b",
        "condition_c",
    }
    assert {row["repetition"] for row in result.trajectories} == {1, 2}
    assert all(row["events"] for row in result.trajectories)
    assert all(
        metrics["total_missions_attempted"] == 2
        for metrics in result.metrics_by_condition.values()
    )

    output = tmp_path / "v2.json"
    result.write_json(output)
    persisted = json.loads(output.read_text(encoding="utf-8"))
    assert len(persisted["trajectories"]) == 6
    assert len(persisted["evaluations"]) == 6


def test_v2_rejects_zero_repetitions():
    with pytest.raises(ValueError, match="at least 1"):
        V2BenchmarkRunner(StateAwareStubLLM(), ToolRegistry(), repetitions=0)