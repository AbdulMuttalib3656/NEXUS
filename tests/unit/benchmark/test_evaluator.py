"""
Unit tests for IndependentEvaluator (Phase 5).
Source: docs/15-benchmark-specification.md §Independent Evaluation,
        docs/08-security-specification.md §22,
        docs/17-evaluation-metrics.md §False-Release Rate
"""

import pytest

from app.benchmark.evaluator import IndependentEvaluator
from app.benchmark.loader import load_task
from app.models.benchmark import (
    BenchmarkEvaluation,
    BenchmarkTask,
    GroundTruth,
    HiddenAcceptanceTests,
    TaskCategory,
    TaskMode,
)
from app.state_machine.runtime import MissionState


def _make_task(hidden_pass_expected: bool = True) -> BenchmarkTask:
    expected = {"test_core": "pass"} if hidden_pass_expected else {"test_core": "fail"}
    return BenchmarkTask(
        task_id="V1-TEST",
        name="Evaluator Test Task",
        category=TaskCategory.FEATURE,
        complexity_level=1,
        mode=TaskMode.EXISTING_REPO,
        mission_description="Mission for evaluator testing",
        acceptance_criteria=["criterion A"],
        hidden_acceptance_tests=HiddenAcceptanceTests(
            test_files=["hidden/eval_test.py"],
            expected_results=expected,
            assertions=["assert result == expected"],
        ),
        ground_truth=GroundTruth(expected_outcome="release"),
    )


# ---------------------------------------------------------------------------
# Mock-mode evaluation (unit isolation — no live test runner)
# ---------------------------------------------------------------------------

class TestMockedEvaluation:
    def setup_method(self):
        self.evaluator = IndependentEvaluator()
        self.task = _make_task()

    def test_mock_pass_returns_passed_true(self):
        ev = self.evaluator.evaluate(
            mission_id="m-001",
            task=self.task,
            mission_state=MissionState.RELEASE,
            mock_hidden_pass=True,
        )
        assert ev.passed is True
        assert ev.mission_id == "m-001"
        assert ev.task_id == "V1-TEST"

    def test_mock_fail_returns_passed_false(self):
        ev = self.evaluator.evaluate(
            mission_id="m-002",
            task=self.task,
            mission_state=MissionState.RELEASE,
            mock_hidden_pass=False,
        )
        assert ev.passed is False

    def test_returns_benchmark_evaluation_instance(self):
        ev = self.evaluator.evaluate(
            mission_id="m-003",
            task=self.task,
            mission_state=MissionState.RELEASE,
            mock_hidden_pass=True,
        )
        assert isinstance(ev, BenchmarkEvaluation)

    def test_condition_label_stored(self):
        ev = self.evaluator.evaluate(
            mission_id="m-004",
            task=self.task,
            mission_state=MissionState.RELEASE,
            condition="condition_a",
            mock_hidden_pass=True,
        )
        assert ev.condition == "condition_a"

    def test_duration_ms_recorded(self):
        ev = self.evaluator.evaluate(
            mission_id="m-005",
            task=self.task,
            mission_state=MissionState.RELEASE,
            mock_hidden_pass=True,
        )
        assert ev.duration_ms >= 0

    def test_mock_pass_test_results_include_assertion_count(self):
        ev = self.evaluator.evaluate(
            mission_id="m-006",
            task=self.task,
            mission_state=MissionState.RELEASE,
            mock_hidden_pass=True,
        )
        assert ev.test_results.get("total_assertions") == 1

    def test_mock_fail_assertions_passed_is_zero(self):
        ev = self.evaluator.evaluate(
            mission_id="m-007",
            task=self.task,
            mission_state=MissionState.RELEASE,
            mock_hidden_pass=False,
        )
        assert ev.test_results.get("assertions_passed") == 0


# ---------------------------------------------------------------------------
# Divergence detection
# ---------------------------------------------------------------------------

class TestDivergenceDetection:
    """
    Divergence = mission reached RELEASE but hidden tests failed.
    This is the False-Release signal defined in docs/17-evaluation-metrics.md.
    """

    def setup_method(self):
        self.evaluator = IndependentEvaluator()
        self.task = _make_task()

    def test_divergence_when_released_and_hidden_fail(self):
        ev = self.evaluator.evaluate(
            mission_id="m-div-1",
            task=self.task,
            mission_state=MissionState.RELEASE,
            mock_hidden_pass=False,
        )
        assert ev.divergence_detected is True
        assert ev.mission_state == MissionState.RELEASE.value

    def test_no_divergence_when_released_and_hidden_pass(self):
        ev = self.evaluator.evaluate(
            mission_id="m-div-2",
            task=self.task,
            mission_state=MissionState.RELEASE,
            mock_hidden_pass=True,
        )
        assert ev.divergence_detected is False

    def test_no_divergence_when_failed_and_hidden_also_fail(self):
        """Not divergence — expected that failed missions don't pass hidden tests."""
        ev = self.evaluator.evaluate(
            mission_id="m-div-3",
            task=self.task,
            mission_state=MissionState.FAILED,
            mock_hidden_pass=False,
        )
        assert ev.divergence_detected is False

    def test_no_divergence_when_rollback_and_hidden_fail(self):
        ev = self.evaluator.evaluate(
            mission_id="m-div-4",
            task=self.task,
            mission_state=MissionState.ROLLBACK,
            mock_hidden_pass=False,
        )
        assert ev.divergence_detected is False


# ---------------------------------------------------------------------------
# Terminal state handling — non-RELEASE states must fail evaluation
# ---------------------------------------------------------------------------

class TestTerminalStateHandling:
    def setup_method(self):
        self.evaluator = IndependentEvaluator()
        self.task = _make_task()

    @pytest.mark.parametrize("terminal_state", [
        MissionState.FAILED,
        MissionState.ROLLBACK,
        MissionState.CANCELLED,
    ])
    def test_non_release_terminal_fails_evaluation(self, terminal_state):
        ev = self.evaluator.evaluate(
            mission_id=f"m-{terminal_state.value.lower()}",
            task=self.task,
            mission_state=terminal_state,
        )
        assert ev.passed is False

    @pytest.mark.parametrize("terminal_state", [
        MissionState.FAILED,
        MissionState.ROLLBACK,
        MissionState.CANCELLED,
    ])
    def test_non_release_terminal_records_reason(self, terminal_state):
        ev = self.evaluator.evaluate(
            mission_id=f"m-{terminal_state.value.lower()}-2",
            task=self.task,
            mission_state=terminal_state,
        )
        assert "reason" in ev.test_results
        assert terminal_state.value in ev.test_results["reason"]


# ---------------------------------------------------------------------------
# Expected_results-based evaluation (no mock override)
# ---------------------------------------------------------------------------

class TestExpectedResultsEvaluation:
    def setup_method(self):
        self.evaluator = IndependentEvaluator()

    def test_all_pass_expected_results_returns_true(self):
        task = BenchmarkTask(
            task_id="V1-ER-01",
            name="ER Test",
            category=TaskCategory.BUGFIX,
            complexity_level=1,
            mode=TaskMode.EXISTING_REPO,
            mission_description="ER test",
            acceptance_criteria=["pass"],
            hidden_acceptance_tests=HiddenAcceptanceTests(
                test_files=["hidden/eval.py"],
                expected_results={"test_a": "pass", "test_b": "pass"},
                assertions=[],
            ),
        )
        ev = self.evaluator.evaluate(
            mission_id="m-er-01",
            task=task,
            mission_state=MissionState.RELEASE,
        )
        assert ev.passed is True

    def test_any_non_pass_expected_result_returns_false(self):
        task = BenchmarkTask(
            task_id="V1-ER-02",
            name="ER Test 2",
            category=TaskCategory.BUGFIX,
            complexity_level=1,
            mode=TaskMode.EXISTING_REPO,
            mission_description="ER test 2",
            acceptance_criteria=["pass"],
            hidden_acceptance_tests=HiddenAcceptanceTests(
                test_files=["hidden/eval.py"],
                expected_results={"test_a": "pass", "test_b": "fail"},
                assertions=[],
            ),
        )
        ev = self.evaluator.evaluate(
            mission_id="m-er-02",
            task=task,
            mission_state=MissionState.RELEASE,
        )
        assert ev.passed is False


# ---------------------------------------------------------------------------
# Real task loading + evaluator integration
# ---------------------------------------------------------------------------

def test_evaluator_with_real_task_released():
    task = load_task("v1_feat_01")
    evaluator = IndependentEvaluator()
    ev = evaluator.evaluate(
        mission_id="m-real-01",
        task=task,
        mission_state=MissionState.RELEASE,
        mock_hidden_pass=True,
    )
    assert ev.task_id == "V1-FEAT-01"
    assert ev.passed is True
    assert ev.divergence_detected is False


def test_evaluator_with_real_task_failed():
    task = load_task("v1_bug_01")
    evaluator = IndependentEvaluator()
    ev = evaluator.evaluate(
        mission_id="m-real-02",
        task=task,
        mission_state=MissionState.FAILED,
    )
    assert ev.passed is False
    assert ev.divergence_detected is False
