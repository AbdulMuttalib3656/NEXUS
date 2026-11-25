"""Fully crossed V2 benchmark execution harness (Phase 7 / Phase 8 Readiness).

Executes benchmark tasks across Condition A, Condition B, and Condition C
with strict parity controls, budget enforcement, telemetry persistence,
randomized task order, and interleaved condition scheduling.

Source: docs/15-benchmark-specification.md, docs/16-experiment-design.md
"""

from __future__ import annotations

import json
import random
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.benchmark.loader import load_all_tasks
from app.benchmark.runner import BenchmarkRunner
from app.evaluation.metrics import compute_comprehensive_metrics
from app.llm.budget import BudgetEnforcingLLMProvider, BudgetExceededError, CallBudgetManager
from app.models.benchmark import (
    CONDITION_CONFIGS,
    BenchmarkEvaluation,
    BenchmarkTask,
    ExperimentCondition,
)
from app.models.failure import FailureRecord
from app.models.llm import LLMProvider
from app.state_machine.runtime import Mission, MissionState
from app.telemetry.collector import MissionTelemetryCollector
from app.tools.base import ToolRegistry


def _event_to_dict(event: Any) -> dict[str, Any]:
    return {
        "sequence": event.sequence,
        "from_state": event.from_state.value if event.from_state else None,
        "to_state": event.to_state.value,
        "reason": event.reason,
        "evidence": event.evidence,
    }


@dataclass
class V2CampaignResult:
    """All persisted records produced by one fully crossed V2 campaign."""

    campaign_name: str
    repetitions: int
    task_ids: list[str]
    summaries: list[dict[str, Any]]
    trajectories: list[dict[str, Any]]
    evaluations: list[BenchmarkEvaluation]
    metrics_by_condition: dict[str, dict[str, Any]]
    started_at: float
    completed_at: float
    seed: int | None = None
    budget_report: dict[str, Any] = field(default_factory=dict)
    telemetry_records: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "campaign_name": self.campaign_name,
            "repetitions": self.repetitions,
            "seed": self.seed,
            "task_ids": self.task_ids,
            "total_missions_attempted": len(self.trajectories),
            "started_at": self.started_at,
            "completed_at": self.completed_at,
            "budget_report": self.budget_report,
            "summaries": self.summaries,
            "trajectories": self.trajectories,
            "telemetry_records": self.telemetry_records,
            "evaluations": [evaluation.to_dict() for evaluation in self.evaluations],
            "metrics_by_condition": self.metrics_by_condition,
        }

    def write_json(self, path: str | Path) -> None:
        destination = Path(path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")


class V2BenchmarkRunner:
    """Run every task under A, B, and C with randomized interleaving and budget enforcement."""

    def __init__(
        self,
        llm: LLMProvider,
        tools: ToolRegistry,
        repetitions: int = 1,
        max_steps_per_mission: int = 15,
        max_recovery_attempts: int = 3,
        max_missions: int = 18,
        max_campaign_calls: int = 150,
        max_mission_calls: int = 10,
        seed: int = 42,
    ) -> None:
        if repetitions < 1:
            raise ValueError("repetitions must be at least 1")
        self.repetitions = repetitions
        self.max_missions = max_missions
        self.seed = seed
        self.max_steps_per_mission = max_steps_per_mission
        self.max_recovery_attempts = max_recovery_attempts

        # Budget enforcement
        self.budget_manager = CallBudgetManager(
            max_campaign_calls=max_campaign_calls,
            max_mission_calls=max_mission_calls,
            max_missions=max_missions,
        )
        if isinstance(llm, BudgetEnforcingLLMProvider):
            self.budget_llm = llm
        else:
            self.budget_llm = BudgetEnforcingLLMProvider(llm, self.budget_manager)

        self.runner = BenchmarkRunner(
            llm=self.budget_llm,
            tools=tools,
            max_steps_per_mission=max_steps_per_mission,
            max_recovery_attempts=max_recovery_attempts,
        )

    def plan_schedule(
        self, tasks: list[BenchmarkTask]
    ) -> list[tuple[int, BenchmarkTask, ExperimentCondition]]:
        """Generate randomized, interleaved schedule bounded by max_missions."""
        rng = random.Random(self.seed)
        shuffled_tasks = list(tasks)
        rng.shuffle(shuffled_tasks)

        schedule: list[tuple[int, BenchmarkTask, ExperimentCondition]] = []
        for repetition in range(1, self.repetitions + 1):
            for task in shuffled_tasks:
                for condition in ExperimentCondition:
                    schedule.append((repetition, task, condition))

        if len(schedule) > self.max_missions:
            schedule = schedule[:self.max_missions]
        return schedule

    async def run_campaign(
        self,
        tasks: list[BenchmarkTask] | None = None,
        campaign_name: str = "v2_fully_crossed",
        repo_path: str | None = None,
        mock_hidden_pass: bool | None = None,
    ) -> V2CampaignResult:
        tasks = tasks or load_all_tasks()
        if not tasks:
            raise ValueError("V2 campaign requires at least one benchmark task")

        started_at = time.time()
        summaries: list[dict[str, Any]] = []
        trajectories: list[dict[str, Any]] = []
        evaluations: list[BenchmarkEvaluation] = []
        telemetry_records: list[dict[str, Any]] = []
        failures_by_condition: dict[str, list[FailureRecord]] = {
            condition.value: [] for condition in ExperimentCondition
        }
        missions_by_condition: dict[str, list[Mission]] = {
            condition.value: [] for condition in ExperimentCondition
        }

        schedule = self.plan_schedule(tasks)

        for repetition, task, condition in schedule:
            condition_name = condition.value
            mission_id = f"{campaign_name}-r{repetition}-{condition_name}-{task.task_id.lower()}-{int(time.time()*1000)%100000}"
            self.budget_llm.set_active_mission(mission_id)

            # Telemetry collector initialization
            tc = MissionTelemetryCollector(
                mission_id=mission_id,
                task_id=task.task_id,
                condition=condition_name,
                repetition=repetition,
                repository=task.initial_repository_state.get("repository_source", {}).get("path", ""),
                base_commit=task.initial_repository_state.get("commit_sha"),
                category=task.category.value if hasattr(task.category, "value") else str(task.category),
                complexity=task.complexity_level,
            )
            self.budget_llm.set_telemetry_collector(tc, mission_id)

            # Check campaign-level budget
            can_start, budget_block_reason = await self.budget_manager.can_start_mission()
            if not can_start:
                # Explicit incomplete mission due to budget exhaustion
                incomplete_mission = Mission(mission_id, list(task.acceptance_criteria), state=MissionState.FAILED)
                incomplete_eval = BenchmarkEvaluation(
                    mission_id=mission_id,
                    task_id=task.task_id,
                    condition=condition_name,
                    passed=False,
                    test_results={"incomplete_reason": "budget_exhausted", "detail": budget_block_reason},
                    mission_state="INCOMPLETE_BUDGET_EXHAUSTED",
                )
                missions_by_condition[condition_name].append(incomplete_mission)
                evaluations.append(incomplete_eval)
                tc.finalize(terminal_status="INCOMPLETE_BUDGET_EXHAUSTED")
                telemetry_records.append(tc.to_dict())
                trajectories.append({
                    "repetition": repetition,
                    "condition": condition_name,
                    "task_id": task.task_id,
                    "mission_id": mission_id,
                    "terminal_state": "INCOMPLETE_BUDGET_EXHAUSTED",
                    "recovery_attempts": 0,
                    "events": [],
                    "failures": [],
                })
                continue

            await self.budget_manager.start_mission(mission_id)

            try:
                mission, evaluation, failures = await self.runner.run_mission(
                    task=task,
                    condition=condition,
                    mission_id_prefix=f"{campaign_name}-r{repetition}",
                    repo_path=repo_path,
                    mock_hidden_pass=mock_hidden_pass,
                    telemetry=tc,
                )
            except BudgetExceededError as exc:
                mission = Mission(mission_id, list(task.acceptance_criteria), state=MissionState.FAILED)
                evaluation = BenchmarkEvaluation(
                    mission_id=mission_id,
                    task_id=task.task_id,
                    condition=condition_name,
                    passed=False,
                    test_results={"incomplete_reason": "budget_exhausted", "error": str(exc)},
                    mission_state="INCOMPLETE_BUDGET_EXHAUSTED",
                )
                failures = []
                tc.finalize(terminal_status="INCOMPLETE_BUDGET_EXHAUSTED")
            except Exception as exc:  # noqa: BLE001
                err_type = type(exc).__name__
                incomplete_status = f"INCOMPLETE_{err_type.upper()}"
                mission = Mission(mission_id, list(task.acceptance_criteria), state=MissionState.FAILED)
                evaluation = BenchmarkEvaluation(
                    mission_id=mission_id,
                    task_id=task.task_id,
                    condition=condition_name,
                    passed=False,
                    test_results={"incomplete_reason": incomplete_status, "error": str(exc)},
                    mission_state=incomplete_status,
                )
                failures = []
                tc.finalize(terminal_status=incomplete_status)

            missions_by_condition[condition_name].append(mission)
            failures_by_condition[condition_name].extend(failures)
            evaluations.append(evaluation)
            telemetry_records.append(tc.to_dict())
            trajectories.append(
                {
                    "repetition": repetition,
                    "condition": condition_name,
                    "task_id": task.task_id,
                    "mission_id": mission.id,
                    "terminal_state": mission.state.value if hasattr(mission.state, "value") else str(mission.state),
                    "recovery_attempts": mission.recovery_attempts,
                    "events": [_event_to_dict(event) for event in mission.events],
                    "failures": [failure.to_dict() for failure in failures],
                }
            )
            self.budget_llm.set_telemetry_collector(None)

        for condition in ExperimentCondition:
            name = condition.value
            summaries.append(
                {
                    "condition": name,
                    "repetitions": self.repetitions,
                    "tasks_per_repetition": len(tasks),
                    "missions_attempted": len(missions_by_condition[name]),
                    "condition_configuration": CONDITION_CONFIGS[condition].to_dict(),
                    "configuration": {
                        "max_steps_per_mission": self.max_steps_per_mission,
                        "max_recovery_attempts": self.max_recovery_attempts,
                    },
                }
            )

        metrics_by_condition = {
            condition.value: compute_comprehensive_metrics(
                missions_by_condition[condition.value],
                [e for e in evaluations if e.condition == condition.value],
                failures_by_condition[condition.value],
            )
            for condition in ExperimentCondition
        }
        return V2CampaignResult(
            campaign_name=campaign_name,
            repetitions=self.repetitions,
            task_ids=[task.task_id for task in tasks],
            summaries=summaries,
            trajectories=trajectories,
            evaluations=evaluations,
            metrics_by_condition=metrics_by_condition,
            started_at=started_at,
            completed_at=time.time(),
            seed=self.seed,
            budget_report=self.budget_manager.get_campaign_budget_report(),
            telemetry_records=telemetry_records,
        )