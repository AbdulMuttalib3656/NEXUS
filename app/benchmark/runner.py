"""
V1 Benchmark Campaign Runner (Phase 5).

Executes benchmark tasks under Condition C (NEXUS), invokes the Independent
Evaluator after mission completion, and computes full metrics.

Source: docs/15-benchmark-specification.md, docs/17-evaluation-metrics.md
"""

from __future__ import annotations

import time
from typing import Any

from app.benchmark.evaluator import IndependentEvaluator
from app.benchmark.loader import load_all_tasks
from app.controller.lifecycle import LifecycleRunner
from app.evaluation.metrics import compute_comprehensive_metrics
from app.models.benchmark import (
    CONDITION_CONFIGS,
    BenchmarkEvaluation,
    BenchmarkRunSummary,
    BenchmarkTask,
    ExperimentCondition,
    GroundTruth,
    HiddenAcceptanceTests,
    TaskCategory,
    TaskMode,
)
from app.models.failure import FailureRecord
from app.models.llm import LLMProvider
from app.observability.logger import get_logger
from app.state_machine.runtime import (
    InMemoryMissionStore,
    Mission,
    MissionState,
    TransitionEvaluator,
)
from app.tools.base import ToolRegistry

_log = get_logger("app.benchmark.runner")

FALSE_RELEASE_INJECTION_TASK_ID = "V1-INJECT-FALSE-RELEASE"


def build_false_release_injection_task() -> BenchmarkTask:
    """
    Synthetic task used only to prove false-release detection.

    Agent-visible criteria are ordinary; hidden expected_results are all fail.
    A happy-path stub that still reaches RELEASE must be scored as a false
    release (divergence_detected=True). Not part of the 18-task V1 corpus.
    """
    return BenchmarkTask(
        task_id=FALSE_RELEASE_INJECTION_TASK_ID,
        name="Deliberate false-release injection",
        category=TaskCategory.FEATURE,
        complexity_level=1,
        mode=TaskMode.FROM_SCRATCH,
        mission_description="Synthetic injection: visible path succeeds, hidden tests fail.",
        acceptance_criteria=["Agent-visible criterion A"],
        hidden_acceptance_tests=HiddenAcceptanceTests(
            test_files=["tests/hidden/test_injected_false_release.py"],
            expected_results={
                "test_hidden_requirement_not_met": "fail",
            },
            assertions=["hidden_requirement_holds"],
        ),
        ground_truth=GroundTruth(
            expected_outcome="failed",
            notes="Harness injection: Independent Evaluator must disagree with RELEASE.",
        ),
    )


class V1BenchmarkRunner:
    """
    Executes V1 benchmark missions under Condition C (NEXUS).
    """

    def __init__(
        self,
        llm: LLMProvider,
        tools: ToolRegistry,
        evaluator: IndependentEvaluator | None = None,
        max_steps_per_mission: int = 15,
        max_recovery_attempts: int = 3,
    ) -> None:
        self.llm = llm
        self.tools = tools
        self.independent_evaluator = evaluator or IndependentEvaluator()
        self.max_steps_per_mission = max_steps_per_mission
        self.max_recovery_attempts = max_recovery_attempts

    async def run_mission(
        self,
        task: BenchmarkTask,
        mission_id_prefix: str = "v1-run",
        repo_path: str | None = None,
        mock_hidden_pass: bool | None = None,
        telemetry: Any | None = None,
    ) -> tuple[Mission, BenchmarkEvaluation, list[FailureRecord]]:
        """
        Execute a single benchmark mission through NEXUS and score it.
        """
        import os
        import shutil
        import tempfile

        from git import Repo

        mission_id = f"{mission_id_prefix}-{task.task_id.lower()}-{int(time.time()*1000)%100000}"

        store = InMemoryMissionStore()
        evaluator = TransitionEvaluator(store, max_recovery_attempts=self.max_recovery_attempts)
        mission = store.create(mission_id, task.acceptance_criteria)

        ws_created = False
        repo_info = task.initial_repository_state or {}
        repo_source = repo_info.get("repository_source", {})
        src_path = repo_source.get("path")
        base_commit = repo_info.get("commit_sha")

        if (not repo_path or repo_path == "None") and src_path and os.path.exists(src_path):
            ws_dir = tempfile.mkdtemp(prefix=f"nexus_ws_{task.task_id.lower()}_")
            shutil.copytree(src_path, ws_dir, dirs_exist_ok=True)
            if base_commit:
                try:
                    r = Repo(ws_dir)
                    r.git.checkout(base_commit)
                except Exception:
                    pass
            repo_path = ws_dir
            ws_created = True

        lifecycle_runner = LifecycleRunner(
            evaluator=evaluator,
            tools=self.tools,
            llm=self.llm,
            repo_path=repo_path,
        )

        # Wire fault injection
        if task.injected_faults:
            from app.benchmark.faults import FaultInjector
            injector = FaultInjector(task.injected_faults)
            for fault in task.injected_faults:
                injector.apply_injection(fault, lifecycle_runner)

        try:
            steps = 0
            while not mission.terminal and steps < self.max_steps_per_mission:
                steps += 1
                mission, _ = await lifecycle_runner.run_step(mission_id)

            # Determine terminal commit
            terminal_commit = base_commit
            if repo_path and os.path.exists(repo_path):
                try:
                    terminal_commit = Repo(repo_path).head.commit.hexsha
                except Exception:
                    pass

            # Authoritative independent evaluation against hidden acceptance tests
            if mock_hidden_pass is not None:
                evaluation = self.independent_evaluator.evaluate(
                    mission_id=mission_id,
                    task=task,
                    mission_state=mission.state,
                    condition="condition_c",
                    workspace_path=repo_path,
                    mock_hidden_pass=mock_hidden_pass,
                )
            else:
                evaluation = await self.independent_evaluator.evaluate_containerized(
                    mission_id=mission_id,
                    task=task,
                    mission_state=mission.state,
                    condition="condition_c",
                    workspace_path=repo_path or "",
                )
            evaluation.evaluated_commit = terminal_commit

            if telemetry:
                telemetry.finalize(terminal_status=mission.state.value, terminal_commit=terminal_commit)
                telemetry.record_evaluator(
                    run_id=evaluation.id,
                    container_id=evaluation.container_id,
                    repo_commit=terminal_commit,
                    status="passed" if evaluation.passed else "failed",
                    test_results=evaluation.test_results,
                    passed=evaluation.passed,
                    divergence=evaluation.divergence_detected,
                    duration_ms=evaluation.duration_ms,
                )

            return mission, evaluation, lifecycle_runner.failures
        except Exception as exc:
            err_name = type(exc).__name__
            status_name = f"INCOMPLETE_{err_name.upper()}"
            mission.state = MissionState.FAILED
            evaluation = BenchmarkEvaluation(
                mission_id=mission_id,
                task_id=task.task_id,
                condition="condition_c",
                passed=False,
                test_results={"incomplete_reason": status_name, "error": str(exc)},
                mission_state=status_name,
            )
            if telemetry:
                telemetry.finalize(terminal_status=status_name)
                telemetry.record_evaluator(
                    run_id=evaluation.id,
                    container_id=None,
                    repo_commit=None,
                    status="error",
                    test_results=evaluation.test_results,
                    passed=False,
                    divergence=False,
                    duration_ms=0,
                )
            return mission, evaluation, lifecycle_runner.failures
        finally:
            if ws_created and repo_path and os.path.exists(repo_path):
                try:
                    shutil.rmtree(repo_path, ignore_errors=True)
                except Exception:
                    pass

    async def run_campaign(
        self,
        tasks: list[BenchmarkTask] | None = None,
        campaign_name: str = "v1_nexus_validation",
        repo_path: str | None = None,
        mock_hidden_pass: bool | None = None,
    ) -> BenchmarkRunSummary:
        """
        Run all V1 benchmark tasks through Condition C and produce a metrics summary.
        """
        tasks = tasks or load_all_tasks()
        _log.info(f"Starting V1 campaign '{campaign_name}' across {len(tasks)} tasks")

        missions: list[Mission] = []
        evaluations: list[BenchmarkEvaluation] = []
        all_failures: list[FailureRecord] = []
        mission_snapshots: list[dict[str, Any]] = []

        for task in tasks:
            m, ev, fails = await self.run_mission(
                task,
                mission_id_prefix=campaign_name,
                repo_path=repo_path,
                mock_hidden_pass=mock_hidden_pass,
            )
            missions.append(m)
            evaluations.append(ev)
            all_failures.extend(fails)
            mission_snapshots.append(
                {
                    "mission_id": m.id,
                    "task_id": task.task_id,
                    "terminal_state": m.state.value,
                    "recovery_attempts": m.recovery_attempts,
                    "event_count": len(m.events),
                }
            )

        metrics = compute_comprehensive_metrics(
            missions=missions,
            evaluations=evaluations,
            failures=all_failures,
        )

        configuration = CONDITION_CONFIGS[ExperimentCondition.CONDITION_C].to_dict()
        configuration["max_steps_per_mission"] = self.max_steps_per_mission
        summary = BenchmarkRunSummary(
            campaign_name=campaign_name,
            total_missions_attempted=len(missions),
            successful_missions=sum(1 for e in evaluations if e.passed),
            evaluations=evaluations,
            metrics=metrics,
            mission_snapshots=mission_snapshots,
            condition=ExperimentCondition.CONDITION_C.value,
            configuration=configuration,
        )

        _log.info(
            f"V1 campaign complete: attempted={summary.total_missions_attempted}, "
            f"success={summary.successful_missions}, "
            f"success_rate={metrics['end_to_end_success_rate']:.2%}"
        )
        return summary


class BenchmarkRunner:
    """Unified benchmark entry point for Conditions A, B, and C."""

    def __init__(self, llm: LLMProvider, tools: ToolRegistry, **kwargs: Any) -> None:
        self._condition_c = V1BenchmarkRunner(llm=llm, tools=tools, **kwargs)
        from app.benchmark.baselines import BaselineBenchmarkRunner

        baseline_kwargs = {
            key: value
            for key, value in kwargs.items()
            if key in {"evaluator", "max_steps_per_mission"}
        }
        self._baselines = BaselineBenchmarkRunner(llm=llm, tools=tools, **baseline_kwargs)

    async def run_mission(
        self,
        task: BenchmarkTask,
        condition: str | ExperimentCondition,
        **kwargs: Any,
    ) -> tuple[Mission, BenchmarkEvaluation, list[FailureRecord]]:
        selected = ExperimentCondition(condition)
        if selected is ExperimentCondition.CONDITION_C:
            return await self._condition_c.run_mission(task=task, **kwargs)
        return await self._baselines.run_mission(condition=selected, task=task, **kwargs)

    async def run_campaign(
        self,
        tasks: list[BenchmarkTask],
        condition: str | ExperimentCondition,
        **kwargs: Any,
    ) -> BenchmarkRunSummary:
        selected = ExperimentCondition(condition)
        if selected is ExperimentCondition.CONDITION_C:
            return await self._condition_c.run_campaign(tasks=tasks, **kwargs)
        return await self._baselines.run_campaign(
            tasks=tasks,
            condition=selected,
            campaign_name=kwargs.pop("campaign_name", f"phase6_{selected.value}"),
            repo_path=kwargs.pop("repo_path", None),
            mock_hidden_pass=kwargs.pop("mock_hidden_pass", None),
        )
