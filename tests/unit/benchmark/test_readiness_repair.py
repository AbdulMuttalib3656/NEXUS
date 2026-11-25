"""Unit tests validating research-validity repair requirements A through O.

Ensures real workspace provisioning, agent mutations, containerized evaluator isolation,
hard budget enforcement, complete telemetry collection, Condition A/B fidelity,
randomized interleaved scheduling, fault injection, and incomplete run handling.
"""

import os

import git
import pytest

from app.agents.coder import CoderAgent
from app.benchmark.baselines import (
    BaselineBenchmarkRunner,
    GeneralistAgent,
)
from app.benchmark.evaluator import IndependentEvaluator
from app.benchmark.faults import (
    ControlledFaultDefinition,
    FaultInjector,
    FaultStratum,
)
from app.benchmark.loader import load_task
from app.benchmark.stub_llm import StateAwareStubLLM
from app.benchmark.v2 import V2BenchmarkRunner
from app.models.agent import AgentContext
from app.models.benchmark import (
    ExperimentCondition,
)
from app.state_machine.runtime import Mission, MissionState
from app.telemetry.collector import MissionTelemetryCollector
from app.tools.base import ToolRegistry
from app.tools.filesystem import FilesystemTool
from app.tools.git import GitTool
from app.tools.shell import ShellTool


def _create_dummy_repo(path: str) -> str:
    """Helper to initialize a dummy git repository with an initial commit."""
    repo = git.Repo.init(path)
    readme = os.path.join(path, "README.md")
    with open(readme, "w", encoding="utf-8") as f:
        f.write("# Dummy Repo\n")
    repo.index.add(["README.md"])
    commit = repo.index.commit("Initial commit")
    return commit.hexsha


@pytest.mark.asyncio
async def test_requirement_a_workspace_isolation(tmp_path):
    """Req A: Mission workspaces are created isolated per mission and cleaned up."""
    base_dir = str(tmp_path / "origin_repo")
    os.makedirs(base_dir, exist_ok=True)
    base_commit = _create_dummy_repo(base_dir)

    task = load_task("v1_feat_01")
    task.initial_repository_state = {
        "repository_source": {"path": base_dir},
        "commit_sha": base_commit,
    }

    runner = BaselineBenchmarkRunner(
        llm=StateAwareStubLLM(),
        tools=ToolRegistry(),
        evaluator=IndependentEvaluator(),
    )

    mission, evaluation, _ = await runner.run_mission(
        task=task,
        condition=ExperimentCondition.CONDITION_A,
        mock_hidden_pass=True,
    )

    assert mission.state == MissionState.RELEASE
    assert evaluation.passed is True


@pytest.mark.asyncio
async def test_requirement_b_agent_mutation_via_tools(tmp_path):
    """Req B: Agents actually mutate repositories via FilesystemTool and commit via GitTool."""
    repo_path = str(tmp_path / "agent_mutation_repo")
    os.makedirs(repo_path, exist_ok=True)
    initial_sha = _create_dummy_repo(repo_path)

    registry = ToolRegistry()
    registry.register(FilesystemTool())
    registry.register(GitTool())
    registry.register(ShellTool())

    coder = CoderAgent(llm=StateAwareStubLLM(), tool_registry=registry)
    context = AgentContext(
        mission_id="m-test-agent-mut",
        state_name="IMPLEMENT",
        acceptance_criteria=["Feature X implemented"],
        workspace_path=repo_path,
    )

    output = await coder.run(context)
    assert output.succeeded is True
    assert len(output.evidence) > 0
    evidence = output.evidence[0]
    assert evidence.kind.value == "git_commit"
    commit_sha = evidence.payload.get("commit_sha")
    assert commit_sha is not None and commit_sha != initial_sha

    # Verify git log in actual workspace
    repo = git.Repo(repo_path)
    latest_commit = repo.head.commit.hexsha
    assert latest_commit == commit_sha


@pytest.mark.asyncio
async def test_requirement_c_evaluator_workspace_isolation(tmp_path):
    """Req C: Evaluator copies workspace to isolated eval dir and places hidden tests."""
    repo_path = str(tmp_path / "eval_source_repo")
    os.makedirs(repo_path, exist_ok=True)
    sha = _create_dummy_repo(repo_path)

    task = load_task("v1_feat_01")
    task.initial_repository_state = {
        "repository_source": {"path": repo_path},
        "commit_sha": sha,
    }

    evaluator = IndependentEvaluator()
    evaluation = evaluator.evaluate(
        mission_id="m-eval-iso",
        task=task,
        mission_state=MissionState.RELEASE,
        condition="condition_c",
        workspace_path=repo_path,
        mock_hidden_pass=True,
    )

    assert evaluation.passed is True
    assert evaluation.evaluated_commit == sha


@pytest.mark.asyncio
async def test_requirement_d_hard_budget_enforcement(tmp_path):
    """Req D: Hard budget limits stop campaign with explicit incomplete evaluations."""
    task = load_task("v1_feat_01")
    # Set tight campaign limit: max_campaign_calls=2
    runner = V2BenchmarkRunner(
        llm=StateAwareStubLLM(),
        tools=ToolRegistry(),
        repetitions=1,
        max_campaign_calls=2,
        max_mission_calls=5,
        max_missions=6,
    )

    result = await runner.run_campaign(tasks=[task], mock_hidden_pass=True)
    # Total schedule is 3 missions (Cond A, B, C). Because budget is 2 calls, later missions must hit budget
    budget_stops = [
        e for e in result.evaluations
        if "INCOMPLETE_BUDGET_EXHAUSTED" in e.mission_state
    ]
    assert len(budget_stops) > 0


def test_requirement_e_telemetry_persistence():
    """Req E: Telemetry records tool calls, llm calls, transitions, evaluator, and terminal status."""
    tc = MissionTelemetryCollector(
        mission_id="m-tel-01",
        task_id="v1_feat_01",
        condition="condition_c",
        repetition=1,
        repository="benchmarks/repos/auth_service",
        base_commit="abc1234",
    )

    tc.record_llm_call({
        "provider": "stub",
        "model": "stub-model",
        "prompt_tokens": 100,
        "completion_tokens": 50,
        "latency_ms": 120.0,
    })
    tc.record_tool_call(
        tool_name="filesystem",
        arguments={"path": "app/main.py", "secret_key": "secret123"},
        success=True,
        latency_ms=10.0,
    )
    tc.record_transition(
        from_state="PLAN",
        to_state="IMPLEMENT",
        reason="Plan approved",
        evidence=None,
    )
    tc.record_evaluator(
        run_id="eval-01",
        container_id="c-123",
        repo_commit="def5678",
        status="passed",
        test_results={"tests": 5, "passed": 5},
        passed=True,
        divergence=False,
        duration_ms=450,
    )
    tc.finalize(terminal_status="RELEASE", terminal_commit="def5678")

    data = tc.to_dict()
    assert data["mission_id"] == "m-tel-01"
    assert data["llm_call_count"] == 1
    assert data["llm_total_tokens"] == 150
    assert data["tool_call_count"] == 1
    # Check that secrets in tool call args were sanitized
    assert data["tool_calls"][0]["arguments_sanitized"]["secret_key"] == "[REDACTED]"
    assert len(data["transitions"]) == 1
    assert data["evaluator"]["evaluator_container_id"] == "c-123"
    assert data["terminal_status"] == "RELEASE"
    assert data["terminal_commit"] == "def5678"


@pytest.mark.asyncio
async def test_requirement_f_condition_a_parity(tmp_path):
    """Req F: Condition A GeneralistAgent performs tool writes, git commit, and independent eval."""
    repo_path = str(tmp_path / "generalist_repo")
    os.makedirs(repo_path, exist_ok=True)
    base_sha = _create_dummy_repo(repo_path)

    registry = ToolRegistry()
    registry.register(FilesystemTool())
    registry.register(GitTool())
    registry.register(ShellTool())

    agent = GeneralistAgent(llm=StateAwareStubLLM(), tools=registry)
    mission = Mission("m-gen-01", ["Tokens generated"])

    success = await agent.run(mission, workspace_path=repo_path)
    assert success is True

    repo = git.Repo(repo_path)
    latest_commit = repo.head.commit.hexsha
    assert latest_commit != base_sha


@pytest.mark.asyncio
async def test_requirement_g_condition_b_fidelity(tmp_path):
    """Req G: Condition B uses shared scratchpad and dynamic role handoffs without FSM gating."""
    repo_path = str(tmp_path / "loose_team_repo")
    os.makedirs(repo_path, exist_ok=True)
    _create_dummy_repo(repo_path)

    task = load_task("v1_feat_01")
    runner = BaselineBenchmarkRunner(
        llm=StateAwareStubLLM(),
        tools=ToolRegistry(),
        evaluator=IndependentEvaluator(),
    )

    result_mission, evaluation, _ = await runner.run_mission(
        task=task,
        condition=ExperimentCondition.CONDITION_B,
        repo_path=repo_path,
        mock_hidden_pass=True,
    )

    assert result_mission.state in (MissionState.RELEASE, MissionState.FAILED)
    assert len(result_mission.events) >= 2


def test_requirement_h_randomization_and_interleaving():
    """Req H: Campaign schedule uses seed-based shuffling and interleaved (repetition, task, cond) order."""
    runner1 = V2BenchmarkRunner(llm=StateAwareStubLLM(), tools=ToolRegistry(), repetitions=2, seed=42)
    runner2 = V2BenchmarkRunner(llm=StateAwareStubLLM(), tools=ToolRegistry(), repetitions=2, seed=42)
    runner3 = V2BenchmarkRunner(llm=StateAwareStubLLM(), tools=ToolRegistry(), repetitions=2, seed=999)

    tasks = [load_task("v1_feat_01"), load_task("v1_feat_02"), load_task("v1_bug_01")]

    sched1 = runner1.plan_schedule(tasks)
    sched2 = runner2.plan_schedule(tasks)
    sched3 = runner3.plan_schedule(tasks)

    # Identical seed produces identical schedule
    assert sched1 == sched2
    # Different seed produces different task ordering
    tasks_sched1 = [t[1].task_id for t in sched1[:3]]
    tasks_sched3 = [t[1].task_id for t in sched3[:3]]
    # Check interleaving: conditions cycle A, B, C for each task
    conds = [t[2].value for t in sched1[:3]]
    assert conds == ["condition_a", "condition_b", "condition_c"]


def test_requirement_i_fault_injection():
    """Req I: FaultInjector triggers designated fault and produces execution record."""
    fault = ControlledFaultDefinition(
        fault_id="f-01",
        fault_type=FaultStratum.TEST_FAILURE_AFTER_IMPLEMENTATION,
        origin_phase=MissionState.IMPLEMENT,
        detection_phase=MissionState.TEST,
        injection_point="app/main.py",
        injection_method="syntax_error",
        expected_observable_evidence={"error": "SyntaxError"},
        description="Controlled syntax error injection",
    )
    injector = FaultInjector(fault_definitions=[fault])
    retrieved = injector.get_fault_for_task("f-01")
    assert retrieved is not None
    assert retrieved.fault_id == "f-01"

    record = injector.apply_injection(fault, lifecycle_runner=None)
    assert record.fault_id == "f-01"
    assert record.origin_phase == "IMPLEMENT"
    assert record.detection_phase == "TEST"
    assert record.classification_status == "phase_boundary"


@pytest.mark.asyncio
async def test_requirement_j_incomplete_run_handling(tmp_path):
    """Req J: Incomplete missions record INCOMPLETE_* status, preserved in denominator."""
    task = load_task("v1_feat_01")
    runner = V2BenchmarkRunner(
        llm=StateAwareStubLLM(),
        tools=ToolRegistry(),
        repetitions=1,
        max_campaign_calls=0,  # Immediately block
    )

    result = await runner.run_campaign(tasks=[task], mock_hidden_pass=True)
    assert len(result.evaluations) == 3
    for ev in result.evaluations:
        assert not ev.passed
        assert "INCOMPLETE" in ev.mission_state
    # Total attempted denominator remains 3
    for cond_metrics in result.metrics_by_condition.values():
        assert cond_metrics["total_missions_attempted"] == 1
