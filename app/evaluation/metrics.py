"""
Evaluation metrics engine (Phase 5).

Pure functions implementing all evaluation metrics strictly from persisted records.
Source: docs/17-evaluation-metrics.md
"""

from __future__ import annotations

from typing import Any

from app.models.benchmark import BenchmarkEvaluation
from app.models.failure import FailureRecord
from app.state_machine.runtime import Mission, MissionState


def calculate_end_to_end_success_rate(
    evaluations: list[BenchmarkEvaluation],
) -> float:
    """
    1. End-to-end success rate:
    successful_missions / total_missions
    where successful means benchmark_evaluations.passed == True.
    """
    if not evaluations:
        return 0.0
    successful = sum(1 for e in evaluations if e.passed)
    return successful / len(evaluations)


def calculate_false_release_rate(
    missions: list[Mission],
    evaluations: list[BenchmarkEvaluation],
) -> float:
    """
    1a. False-release rate:
    missions_released_but_failed_evaluator / missions_released
    where a mission is counted if mission.state is RELEASE but benchmark_evaluations.passed is False.
    """
    eval_by_id = {e.mission_id: e for e in evaluations}
    released = [m for m in missions if m.state is MissionState.RELEASE]
    if not released:
        return 0.0

    false_releases = 0
    for m in released:
        ev = eval_by_id.get(m.id)
        if ev and not ev.passed:
            false_releases += 1

    return false_releases / len(released)


def calculate_recovery_success_rate(
    missions: list[Mission],
    evaluations: list[BenchmarkEvaluation] | None = None,
) -> float:
    """
    2. Recovery success rate:
    missions_recovered / missions_that_entered_recovery
    where entered recovery means mission.recovery_attempts > 0,
    and recovered means subsequently reached RELEASE (and passed evaluation if provided).
    """
    eval_by_id = {e.mission_id: e for e in evaluations} if evaluations else {}
    entered_recovery = [m for m in missions if m.recovery_attempts > 0]
    if not entered_recovery:
        return 0.0

    recovered = 0
    for m in entered_recovery:
        if m.state is MissionState.RELEASE:
            ev = eval_by_id.get(m.id)
            # If evaluation exists, it must have passed; otherwise state release counts
            if ev is None or ev.passed:
                recovered += 1

    return recovered / len(entered_recovery)


def calculate_phase_boundary_failure_rate(
    failures: list[FailureRecord],
) -> float:
    """
    3. Phase-boundary failure rate:
    failures_where_originating_state != detecting_state / total_failures.
    """
    if not failures:
        return 0.0

    cross_phase = 0
    for f in failures:
        # Cross phase if category indicates mismatch between origin and detection,
        # e.g., category is IMPLEMENTATION but detected in DEPLOY/OBSERVE,
        # or category is CROSS_PHASE
        detecting = f.state_origin
        if f.category.value in {"cross_phase_failure", "deployment"} and detecting in {"OBSERVE", "VERIFY"} or f.category.value == "implementation" and detecting not in {"PLAN", "IMPLEMENT"}:
            cross_phase += 1

    return cross_phase / len(failures)


def calculate_regression_rate(
    missions_with_repairs_count: int,
    regressions_count: int,
) -> float:
    """
    4. Regression rate:
    missions_where_a_previously_passing_test_fails_after_repair / missions_with_at_least_one_repair.
    """
    if missions_with_repairs_count == 0:
        return 0.0
    return min(1.0, regressions_count / missions_with_repairs_count)


def calculate_first_pass_success_rate(
    missions: list[Mission],
    evaluations: list[BenchmarkEvaluation],
) -> float:
    """
    Secondary: First-pass success:
    first_pass_successes / total_missions
    Reaches RELEASE with recovery_attempts == 0 and passed evaluation.
    """
    if not missions:
        return 0.0
    eval_by_id = {e.mission_id: e for e in evaluations}
    first_pass = 0
    for m in missions:
        if m.state is MissionState.RELEASE and m.recovery_attempts == 0:
            ev = eval_by_id.get(m.id)
            if ev and ev.passed:
                first_pass += 1
    return first_pass / len(missions)


def calculate_rollback_frequency(
    missions: list[Mission],
) -> float:
    """
    Secondary: Rollback frequency:
    missions_with_status_rolled_back / total_missions.
    """
    if not missions:
        return 0.0
    rolled_back = sum(1 for m in missions if m.state is MissionState.ROLLBACK)
    return rolled_back / len(missions)


def compute_comprehensive_metrics(
    missions: list[Mission],
    evaluations: list[BenchmarkEvaluation],
    failures: list[FailureRecord] | None = None,
    regressions_count: int = 0,
) -> dict[str, Any]:
    """
    Aggregate all primary and secondary evaluation metrics per docs/17-evaluation-metrics.md.
    Always includes total_missions_attempted as denominator.
    """
    failures = failures or []
    total = len(missions)

    missions_with_repairs = sum(1 for m in missions if m.recovery_attempts > 0)

    return {
        "total_missions_attempted": total,
        "successful_missions": sum(1 for e in evaluations if e.passed),
        "end_to_end_success_rate": calculate_end_to_end_success_rate(evaluations),
        "false_release_rate": calculate_false_release_rate(missions, evaluations),
        "recovery_success_rate": calculate_recovery_success_rate(missions, evaluations),
        "phase_boundary_failure_rate": calculate_phase_boundary_failure_rate(failures),
        "regression_rate": calculate_regression_rate(missions_with_repairs, regressions_count),
        "first_pass_success_rate": calculate_first_pass_success_rate(missions, evaluations),
        "rollback_frequency": calculate_rollback_frequency(missions),
        "total_failures_recorded": len(failures),
        "mean_recovery_attempts": (
            sum(m.recovery_attempts for m in missions) / total if total > 0 else 0.0
        ),
    }
