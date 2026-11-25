"""
Benchmark data models (Phase 5).

Source: docs/15-benchmark-specification.md, docs/11-data-model.md
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class TaskCategory(str, Enum):
    """The 11 canonical benchmark task categories per docs/15-benchmark-specification.md."""

    FEATURE = "feature"
    BUGFIX = "bugfix"
    API_MODIFICATION = "api_modification"
    VALIDATION = "validation"
    TEST_REPAIR = "test_repair"
    CONFIG_CHANGE = "config_change"
    DEPENDENCY_CHANGE = "dependency_change"
    DEPLOYMENT_FAILURE = "deployment_failure"
    RUNTIME_FAILURE = "runtime_failure"
    REGRESSION_RECOVERY = "regression_recovery"
    CROSS_PHASE_FAILURE = "cross_phase_failure"


class TaskMode(str, Enum):
    """Execution mode for a benchmark task."""

    EXISTING_REPO = "existing_repo"
    FROM_SCRATCH = "from_scratch"


class ExperimentCondition(str, Enum):
    """Controlled benchmark conditions used by the A/B/C experiment."""

    CONDITION_A = "condition_a"
    CONDITION_B = "condition_b"
    CONDITION_C = "condition_c"


@dataclass
class RepositorySource:
    """Source definition for initial repository state."""

    type: str  # "local_path" | "git_url"
    path: str | None = None
    url: str | None = None


@dataclass
class InjectedFault:
    """Explicit fault definition injected for recovery benchmark tasks."""

    type: str
    location: str
    description: str


@dataclass
class HiddenAcceptanceTests:
    """
    Hidden acceptance tests executed ONLY by the Independent Evaluator.

    CRITICAL SECURITY CONTRACT:
    Must NEVER be exposed to or queryable by any agent, prompt, or baseline role.
    Source: docs/15-benchmark-specification.md §Independent Evaluation,
            docs/08-security-specification.md §22
    """

    test_files: list[str] = field(default_factory=list)
    expected_results: dict[str, str] = field(default_factory=dict)
    assertions: list[str] = field(default_factory=list)


@dataclass
class GroundTruth:
    """Expected outcome and analysis notes authored by benchmark designer."""

    expected_outcome: str  # "release" | "rollback" | "failed"
    notes: str = ""


@dataclass
class ReproducibilityConfig:
    """Seeds and pinned dependency configurations."""

    seed: str | None = None
    fixed_dependency_versions: dict[str, str] = field(default_factory=dict)


@dataclass
class ScoringConfig:
    """Primary evaluation metric for this task."""

    primary_metric: str = "independent_evaluator_pass"
    notes: str = ""


@dataclass(frozen=True)
class ConditionConfig:
    """Recorded orchestration differences while parity controls stay explicit."""

    condition: ExperimentCondition
    label: str
    orchestration: str
    phase_separation: bool
    explicit_state_machine: bool
    evidence_gating: bool
    role_count: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "condition": self.condition.value,
            "label": self.label,
            "orchestration": self.orchestration,
            "phase_separation": self.phase_separation,
            "explicit_state_machine": self.explicit_state_machine,
            "evidence_gating": self.evidence_gating,
            "role_count": self.role_count,
            "controls": {
                "same_llm_provider": True,
                "same_tools": True,
                "same_tasks": True,
                "same_independent_evaluator": True,
            },
        }


CONDITION_CONFIGS: dict[ExperimentCondition, ConditionConfig] = {
    ExperimentCondition.CONDITION_A: ConditionConfig(
        condition=ExperimentCondition.CONDITION_A,
        label="generalist_single_agent",
        orchestration="single_generalist_until_completion",
        phase_separation=False,
        explicit_state_machine=False,
        evidence_gating=False,
        role_count=1,
    ),
    ExperimentCondition.CONDITION_B: ConditionConfig(
        condition=ExperimentCondition.CONDITION_B,
        label="loosely_coordinated_multi_agent",
        orchestration="free_form_role_handoffs",
        phase_separation=False,
        explicit_state_machine=False,
        evidence_gating=False,
        role_count=5,
    ),
    ExperimentCondition.CONDITION_C: ConditionConfig(
        condition=ExperimentCondition.CONDITION_C,
        label="nexus",
        orchestration="controller_owned_evidence_gated_lifecycle",
        phase_separation=True,
        explicit_state_machine=True,
        evidence_gating=True,
        role_count=5,
    ),
}


@dataclass
class BenchmarkTask:
    """
    Authoritative benchmark task definition.
    """

    task_id: str
    name: str
    category: TaskCategory
    complexity_level: int
    mode: TaskMode
    mission_description: str
    acceptance_criteria: list[str]
    initial_repository_state: dict[str, Any] = field(default_factory=dict)
    injected_faults: list[InjectedFault] = field(default_factory=list)
    hidden_acceptance_tests: HiddenAcceptanceTests = field(default_factory=HiddenAcceptanceTests)
    ground_truth: GroundTruth = field(default_factory=lambda: GroundTruth(expected_outcome="release"))
    reproducibility: ReproducibilityConfig = field(default_factory=ReproducibilityConfig)
    scoring: ScoringConfig = field(default_factory=ScoringConfig)

    def to_agent_dict(self) -> dict[str, Any]:
        """
        Produce sanitized task definition for agent consumption.

        STRIPS hidden_acceptance_tests and ground_truth completely.
        """
        return {
            "task_id": self.task_id,
            "name": self.name,
            "category": self.category.value,
            "complexity_level": self.complexity_level,
            "mode": self.mode.value,
            "mission_description": self.mission_description,
            "acceptance_criteria": list(self.acceptance_criteria),
            "initial_repository_state": self.initial_repository_state,
            "reproducibility": {
                "seed": self.reproducibility.seed,
                "fixed_dependency_versions": self.reproducibility.fixed_dependency_versions,
            },
        }


@dataclass
class BenchmarkEvaluation:
    """
    Authoritative evaluation output produced by the Independent Evaluator.

    Source: docs/15-benchmark-specification.md §Independent Evaluation
    """

    mission_id: str
    task_id: str
    condition: str  # "condition_c" for NEXUS, "condition_a", "condition_b"
    passed: bool
    test_results: dict[str, Any] = field(default_factory=dict)
    divergence_detected: bool = False  # True if mission self-released but hidden tests failed
    mission_state: str | None = None  # terminal MissionState value at evaluation time
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    duration_ms: int = 0
    container_id: str | None = None
    evaluated_commit: str | None = None
    evaluator_workspace: str | None = None
    timestamp: float = field(default_factory=time.time)
    # Containerized evaluation metadata (evaluate_containerized() only)
    container_used: bool = False   # True when pytest ran inside Docker
    container_exit_code: int | None = None  # raw pytest exit code from container
    container_stdout: str | None = None     # truncated stdout for audit trail

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "mission_id": self.mission_id,
            "task_id": self.task_id,
            "condition": self.condition,
            "passed": self.passed,
            "test_results": self.test_results,
            "divergence_detected": self.divergence_detected,
            "mission_state": self.mission_state,
            "duration_ms": self.duration_ms,
            "container_id": self.container_id,
            "evaluated_commit": self.evaluated_commit,
            "evaluator_workspace": self.evaluator_workspace,
            "timestamp": self.timestamp,
            "container_used": self.container_used,
            "container_exit_code": self.container_exit_code,
            "container_stdout": self.container_stdout,
        }


@dataclass
class BenchmarkRunSummary:
    """Campaign-level evaluation rollup."""

    campaign_name: str
    total_missions_attempted: int
    successful_missions: int
    evaluations: list[BenchmarkEvaluation] = field(default_factory=list)
    metrics: dict[str, Any] = field(default_factory=dict)
    mission_snapshots: list[dict[str, Any]] = field(default_factory=list)
    condition: str = ExperimentCondition.CONDITION_C.value
    configuration: dict[str, Any] = field(default_factory=dict)
    timestamp: float = field(default_factory=time.time)
