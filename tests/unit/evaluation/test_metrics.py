"""
Unit tests for evaluation metrics engine (Phase 5).
Source: docs/17-evaluation-metrics.md
"""

import pytest

from app.evaluation.metrics import (
    calculate_end_to_end_success_rate,
    calculate_false_release_rate,
    calculate_first_pass_success_rate,
    calculate_phase_boundary_failure_rate,
    calculate_recovery_success_rate,
    calculate_regression_rate,
    calculate_rollback_frequency,
    compute_comprehensive_metrics,
)
from app.models.benchmark import BenchmarkEvaluation
from app.models.failure import FailureCategory, FailureRecord
from app.state_machine.runtime import (
    Mission,
    MissionState,
)

# ---------------------------------------------------------------------------
# Test Helpers
# ---------------------------------------------------------------------------

def _eval(mission_id: str, passed: bool, condition: str = "condition_c") -> BenchmarkEvaluation:
    return BenchmarkEvaluation(
        mission_id=mission_id,
        task_id="V1-TEST",
        condition=condition,
        passed=passed,
    )


def _mission(
    mission_id: str,
    state: MissionState = MissionState.RELEASE,
    recovery_attempts: int = 0,
) -> Mission:
    m = Mission(id=mission_id, acceptance_criteria=["c"], state=state, recovery_attempts=recovery_attempts)
    return m


def _failure(
    mission_id: str,
    category: FailureCategory,
    state_origin: str = "IMPLEMENT",
) -> FailureRecord:
    return FailureRecord(
        mission_id=mission_id,
        state_origin=state_origin,
        category=category,
    )


# ---------------------------------------------------------------------------
# 1. End-to-end success rate
# ---------------------------------------------------------------------------

class TestEndToEndSuccessRate:
    def test_all_pass(self):
        evs = [_eval("m1", True), _eval("m2", True), _eval("m3", True)]
        assert calculate_end_to_end_success_rate(evs) == 1.0

    def test_all_fail(self):
        evs = [_eval("m1", False), _eval("m2", False)]
        assert calculate_end_to_end_success_rate(evs) == 0.0

    def test_mixed(self):
        evs = [_eval("m1", True), _eval("m2", False), _eval("m3", True), _eval("m4", False)]
        assert calculate_end_to_end_success_rate(evs) == 0.5

    def test_empty(self):
        assert calculate_end_to_end_success_rate([]) == 0.0

    def test_single_pass(self):
        assert calculate_end_to_end_success_rate([_eval("m1", True)]) == 1.0

    def test_single_fail(self):
        assert calculate_end_to_end_success_rate([_eval("m1", False)]) == 0.0


# ---------------------------------------------------------------------------
# 1a. False-release rate
# ---------------------------------------------------------------------------

class TestFalseReleaseRate:
    def test_no_false_releases(self):
        missions = [_mission("m1", MissionState.RELEASE), _mission("m2", MissionState.RELEASE)]
        evals = [_eval("m1", True), _eval("m2", True)]
        assert calculate_false_release_rate(missions, evals) == 0.0

    def test_all_false_releases(self):
        missions = [_mission("m1", MissionState.RELEASE), _mission("m2", MissionState.RELEASE)]
        evals = [_eval("m1", False), _eval("m2", False)]
        result = calculate_false_release_rate(missions, evals)
        assert result == 1.0

    def test_partial_false_releases(self):
        missions = [
            _mission("m1", MissionState.RELEASE),
            _mission("m2", MissionState.RELEASE),
            _mission("m3", MissionState.RELEASE),
            _mission("m4", MissionState.RELEASE),
        ]
        evals = [_eval("m1", False), _eval("m2", True), _eval("m3", True), _eval("m4", False)]
        result = calculate_false_release_rate(missions, evals)
        assert result == pytest.approx(0.5)

    def test_no_released_missions(self):
        missions = [_mission("m1", MissionState.FAILED)]
        evals = [_eval("m1", False)]
        assert calculate_false_release_rate(missions, evals) == 0.0

    def test_non_released_missions_excluded(self):
        """Only RELEASE state missions count as denominator."""
        missions = [
            _mission("m1", MissionState.RELEASE),
            _mission("m2", MissionState.FAILED),
            _mission("m3", MissionState.ROLLBACK),
        ]
        evals = [_eval("m1", False), _eval("m2", False), _eval("m3", False)]
        # Only m1 is RELEASE; it failed hidden tests → FRR = 1.0
        assert calculate_false_release_rate(missions, evals) == 1.0

    def test_empty_inputs(self):
        assert calculate_false_release_rate([], []) == 0.0


# ---------------------------------------------------------------------------
# 2. Recovery success rate
# ---------------------------------------------------------------------------

class TestRecoverySuccessRate:
    def test_no_recovery_attempts(self):
        missions = [_mission("m1", MissionState.RELEASE, recovery_attempts=0)]
        assert calculate_recovery_success_rate(missions) == 0.0

    def test_all_recovered(self):
        missions = [
            _mission("m1", MissionState.RELEASE, recovery_attempts=1),
            _mission("m2", MissionState.RELEASE, recovery_attempts=2),
        ]
        evals = [_eval("m1", True), _eval("m2", True)]
        result = calculate_recovery_success_rate(missions, evals)
        assert result == 1.0

    def test_none_recovered(self):
        missions = [
            _mission("m1", MissionState.FAILED, recovery_attempts=2),
            _mission("m2", MissionState.ROLLBACK, recovery_attempts=1),
        ]
        assert calculate_recovery_success_rate(missions) == 0.0

    def test_partial_recovery(self):
        missions = [
            _mission("m1", MissionState.RELEASE, recovery_attempts=1),
            _mission("m2", MissionState.FAILED, recovery_attempts=2),
        ]
        evals = [_eval("m1", True)]
        result = calculate_recovery_success_rate(missions, evals)
        assert result == pytest.approx(0.5)

    def test_recovery_with_failed_hidden_tests_not_counted(self):
        """RELEASE state but hidden eval failed → not a valid recovery."""
        missions = [_mission("m1", MissionState.RELEASE, recovery_attempts=1)]
        evals = [_eval("m1", False)]
        result = calculate_recovery_success_rate(missions, evals)
        assert result == 0.0

    def test_recovery_without_evaluations_uses_state(self):
        """If no evaluations provided, RELEASE state counts as recovered."""
        missions = [_mission("m1", MissionState.RELEASE, recovery_attempts=1)]
        result = calculate_recovery_success_rate(missions)
        assert result == 1.0


# ---------------------------------------------------------------------------
# 3. Phase-boundary failure rate
# ---------------------------------------------------------------------------

class TestPhaseBoundaryFailureRate:
    def test_no_failures(self):
        assert calculate_phase_boundary_failure_rate([]) == 0.0

    def test_no_cross_phase(self):
        failures = [
            _failure("m1", FailureCategory.IMPLEMENTATION, "IMPLEMENT"),
            _failure("m2", FailureCategory.TEST, "TEST"),
        ]
        assert calculate_phase_boundary_failure_rate(failures) == 0.0

    def test_cross_phase_failure(self):
        failures = [
            _failure("m1", FailureCategory.IMPLEMENTATION, "OBSERVE"),
            _failure("m2", FailureCategory.IMPLEMENTATION, "IMPLEMENT"),
        ]
        rate = calculate_phase_boundary_failure_rate(failures)
        assert 0.0 < rate <= 1.0

    def test_all_cross_phase(self):
        failures = [
            _failure("m1", FailureCategory.IMPLEMENTATION, "OBSERVE"),
        ]
        rate = calculate_phase_boundary_failure_rate(failures)
        assert rate == 1.0


# ---------------------------------------------------------------------------
# 4. Regression rate
# ---------------------------------------------------------------------------

class TestRegressionRate:
    def test_no_repairs(self):
        assert calculate_regression_rate(0, 0) == 0.0

    def test_no_regressions(self):
        assert calculate_regression_rate(5, 0) == 0.0

    def test_all_regressed(self):
        assert calculate_regression_rate(5, 5) == 1.0

    def test_partial_regression(self):
        result = calculate_regression_rate(4, 2)
        assert result == pytest.approx(0.5)

    def test_capped_at_one(self):
        # More regressions than repairs (data integrity edge case)
        result = calculate_regression_rate(2, 5)
        assert result == 1.0


# ---------------------------------------------------------------------------
# Secondary: First-pass success rate
# ---------------------------------------------------------------------------

class TestFirstPassSuccessRate:
    def test_no_missions(self):
        assert calculate_first_pass_success_rate([], []) == 0.0

    def test_all_first_pass(self):
        missions = [
            _mission("m1", MissionState.RELEASE, recovery_attempts=0),
            _mission("m2", MissionState.RELEASE, recovery_attempts=0),
        ]
        evals = [_eval("m1", True), _eval("m2", True)]
        assert calculate_first_pass_success_rate(missions, evals) == 1.0

    def test_recovery_mission_excluded_from_first_pass(self):
        missions = [
            _mission("m1", MissionState.RELEASE, recovery_attempts=0),
            _mission("m2", MissionState.RELEASE, recovery_attempts=1),
        ]
        evals = [_eval("m1", True), _eval("m2", True)]
        rate = calculate_first_pass_success_rate(missions, evals)
        assert rate == pytest.approx(0.5)

    def test_hidden_eval_fail_not_counted(self):
        missions = [_mission("m1", MissionState.RELEASE, recovery_attempts=0)]
        evals = [_eval("m1", False)]
        assert calculate_first_pass_success_rate(missions, evals) == 0.0


# ---------------------------------------------------------------------------
# Secondary: Rollback frequency
# ---------------------------------------------------------------------------

class TestRollbackFrequency:
    def test_no_missions(self):
        assert calculate_rollback_frequency([]) == 0.0

    def test_no_rollbacks(self):
        missions = [
            _mission("m1", MissionState.RELEASE),
            _mission("m2", MissionState.FAILED),
        ]
        assert calculate_rollback_frequency(missions) == 0.0

    def test_all_rollbacks(self):
        missions = [_mission("m1", MissionState.ROLLBACK), _mission("m2", MissionState.ROLLBACK)]
        assert calculate_rollback_frequency(missions) == 1.0

    def test_partial_rollback(self):
        missions = [
            _mission("m1", MissionState.ROLLBACK),
            _mission("m2", MissionState.RELEASE),
            _mission("m3", MissionState.RELEASE),
            _mission("m4", MissionState.RELEASE),
        ]
        assert calculate_rollback_frequency(missions) == pytest.approx(0.25)


# ---------------------------------------------------------------------------
# compute_comprehensive_metrics — aggregate
# ---------------------------------------------------------------------------

class TestComputeComprehensiveMetrics:
    def _make_scenario(self):
        missions = [
            _mission("m1", MissionState.RELEASE, recovery_attempts=0),
            _mission("m2", MissionState.RELEASE, recovery_attempts=1),
            _mission("m3", MissionState.FAILED, recovery_attempts=2),
            _mission("m4", MissionState.ROLLBACK, recovery_attempts=1),
        ]
        evals = [
            _eval("m1", True),
            _eval("m2", True),
            _eval("m3", False),
            _eval("m4", False),
        ]
        failures = [
            _failure("m3", FailureCategory.IMPLEMENTATION, "IMPLEMENT"),
        ]
        return missions, evals, failures

    def test_returns_all_required_keys(self):
        missions, evals, failures = self._make_scenario()
        result = compute_comprehensive_metrics(missions, evals, failures)
        required_keys = {
            "total_missions_attempted",
            "successful_missions",
            "end_to_end_success_rate",
            "false_release_rate",
            "recovery_success_rate",
            "phase_boundary_failure_rate",
            "regression_rate",
            "first_pass_success_rate",
            "rollback_frequency",
            "total_failures_recorded",
            "mean_recovery_attempts",
        }
        assert required_keys.issubset(result.keys()), f"Missing keys: {required_keys - result.keys()}"

    def test_total_missions_count(self):
        missions, evals, failures = self._make_scenario()
        result = compute_comprehensive_metrics(missions, evals, failures)
        assert result["total_missions_attempted"] == 4

    def test_successful_missions_count(self):
        missions, evals, failures = self._make_scenario()
        result = compute_comprehensive_metrics(missions, evals, failures)
        assert result["successful_missions"] == 2

    def test_rates_are_floats(self):
        missions, evals, failures = self._make_scenario()
        result = compute_comprehensive_metrics(missions, evals, failures)
        for key in ("end_to_end_success_rate", "false_release_rate", "recovery_success_rate",
                    "rollback_frequency", "first_pass_success_rate"):
            assert isinstance(result[key], float), f"{key} should be float"

    def test_rates_in_0_1_range(self):
        missions, evals, failures = self._make_scenario()
        result = compute_comprehensive_metrics(missions, evals, failures)
        for key in ("end_to_end_success_rate", "false_release_rate", "recovery_success_rate",
                    "rollback_frequency", "first_pass_success_rate"):
            assert 0.0 <= result[key] <= 1.0, f"{key} = {result[key]} out of range"

    def test_mean_recovery_attempts(self):
        missions, evals, failures = self._make_scenario()
        result = compute_comprehensive_metrics(missions, evals, failures)
        # recovery_attempts: 0 + 1 + 2 + 1 = 4, mean = 4/4 = 1.0
        assert result["mean_recovery_attempts"] == pytest.approx(1.0)

    def test_empty_missions(self):
        result = compute_comprehensive_metrics([], [], [])
        assert result["total_missions_attempted"] == 0
        assert result["end_to_end_success_rate"] == 0.0
        assert result["mean_recovery_attempts"] == 0.0

    def test_no_failures_arg(self):
        missions = [_mission("m1", MissionState.RELEASE, recovery_attempts=0)]
        evals = [_eval("m1", True)]
        result = compute_comprehensive_metrics(missions, evals)
        assert result["total_failures_recorded"] == 0

    def test_regression_rate_in_result(self):
        missions, evals, failures = self._make_scenario()
        result = compute_comprehensive_metrics(missions, evals, failures, regressions_count=1)
        # 3 missions with recovery_attempts > 0 (m2=1, m3=2, m4=1); 1 regression → 1/3
        assert result["regression_rate"] == pytest.approx(1 / 3)
