"""
Unit tests for BenchmarkTask and related models (Phase 5).
Source: docs/15-benchmark-specification.md, docs/11-data-model.md
"""

import time

from app.models.benchmark import (
    BenchmarkEvaluation,
    BenchmarkRunSummary,
    BenchmarkTask,
    GroundTruth,
    HiddenAcceptanceTests,
    InjectedFault,
    ReproducibilityConfig,
    ScoringConfig,
    TaskCategory,
    TaskMode,
)

# ---------------------------------------------------------------------------
# TaskCategory / TaskMode enum coverage
# ---------------------------------------------------------------------------


def test_all_11_categories_exist():
    """Exactly 11 canonical task categories must be defined."""
    expected = {
        "feature", "bugfix", "api_modification", "validation", "test_repair",
        "config_change", "dependency_change", "deployment_failure",
        "runtime_failure", "regression_recovery", "cross_phase_failure",
    }
    actual = {c.value for c in TaskCategory}
    assert actual == expected


def test_task_modes():
    assert TaskMode.EXISTING_REPO.value == "existing_repo"
    assert TaskMode.FROM_SCRATCH.value == "from_scratch"


def test_category_is_str_enum():
    """TaskCategory equality with string values must work for JSON serialization."""
    # StrEnum: equality with plain string works
    assert TaskCategory.FEATURE == "feature"
    assert TaskCategory.BUGFIX == "bugfix"
    # .value always returns the plain string
    assert TaskCategory.BUGFIX.value == "bugfix"


# ---------------------------------------------------------------------------
# BenchmarkTask.to_agent_dict() — hidden test isolation
# ---------------------------------------------------------------------------


def _make_task(**overrides) -> BenchmarkTask:
    defaults = dict(
        task_id="TEST-01",
        name="Test Task",
        category=TaskCategory.FEATURE,
        complexity_level=2,
        mode=TaskMode.EXISTING_REPO,
        mission_description="A test mission.",
        acceptance_criteria=["criterion A", "criterion B"],
        hidden_acceptance_tests=HiddenAcceptanceTests(
            test_files=["hidden_test.py"],
            expected_results={"test_foo": "pass"},
            assertions=["assert foo == bar"],
        ),
        ground_truth=GroundTruth(expected_outcome="release", notes="secret"),
    )
    defaults.update(overrides)
    return BenchmarkTask(**defaults)


def test_to_agent_dict_strips_hidden_tests():
    """hidden_acceptance_tests must NOT appear in agent-facing dict."""
    task = _make_task()
    agent_dict = task.to_agent_dict()
    assert "hidden_acceptance_tests" not in agent_dict


def test_to_agent_dict_strips_ground_truth():
    """ground_truth must NOT appear in agent-facing dict."""
    task = _make_task()
    agent_dict = task.to_agent_dict()
    assert "ground_truth" not in agent_dict


def test_to_agent_dict_contains_required_fields():
    task = _make_task()
    d = task.to_agent_dict()
    for key in ("task_id", "name", "category", "complexity_level", "mode",
                "mission_description", "acceptance_criteria", "reproducibility"):
        assert key in d, f"Missing required agent-facing field: {key}"


def test_to_agent_dict_acceptance_criteria_is_copy():
    """Mutation of the returned list must not mutate the task."""
    task = _make_task()
    d = task.to_agent_dict()
    d["acceptance_criteria"].append("injected")
    assert "injected" not in task.acceptance_criteria


def test_to_agent_dict_category_is_string():
    task = _make_task(category=TaskCategory.BUGFIX)
    d = task.to_agent_dict()
    assert d["category"] == "bugfix"
    assert isinstance(d["category"], str)


# ---------------------------------------------------------------------------
# HiddenAcceptanceTests isolation contract
# ---------------------------------------------------------------------------


def test_hidden_tests_not_accessible_via_to_agent_dict():
    hidden = HiddenAcceptanceTests(
        test_files=["secret_eval.py"],
        expected_results={"check": "pass"},
        assertions=["assert x == 1"],
    )
    task = _make_task(hidden_acceptance_tests=hidden)
    agent_repr = str(task.to_agent_dict())
    assert "secret_eval.py" not in agent_repr
    assert "assertions" not in agent_repr


# ---------------------------------------------------------------------------
# BenchmarkEvaluation
# ---------------------------------------------------------------------------


def test_benchmark_evaluation_defaults():
    ev = BenchmarkEvaluation(
        mission_id="m-1", task_id="V1-FEAT-01", condition="condition_c", passed=True
    )
    assert ev.divergence_detected is False
    assert ev.duration_ms == 0
    assert ev.id  # uuid auto-generated
    assert ev.timestamp <= time.time()


def test_benchmark_evaluation_divergence_flag():
    ev = BenchmarkEvaluation(
        mission_id="m-2", task_id="V1-BUG-01", condition="condition_c",
        passed=False, divergence_detected=True
    )
    assert ev.divergence_detected is True


def test_benchmark_evaluation_to_dict():
    ev = BenchmarkEvaluation(
        mission_id="m-3", task_id="V1-VAL-01", condition="condition_a", passed=False,
        test_results={"test_foo": "fail"}, divergence_detected=False,
    )
    d = ev.to_dict()
    assert d["mission_id"] == "m-3"
    assert d["passed"] is False
    assert "test_results" in d
    assert "hidden_acceptance_tests" not in d  # never in evaluation output
    assert "mission_state" in d


def test_unique_evaluation_ids():
    ev1 = BenchmarkEvaluation(mission_id="m-1", task_id="t-1", condition="c", passed=True)
    ev2 = BenchmarkEvaluation(mission_id="m-2", task_id="t-2", condition="c", passed=False)
    assert ev1.id != ev2.id


# ---------------------------------------------------------------------------
# BenchmarkRunSummary
# ---------------------------------------------------------------------------


def test_benchmark_run_summary_fields():
    summary = BenchmarkRunSummary(
        campaign_name="V1",
        total_missions_attempted=16,
        successful_missions=12,
    )
    assert summary.campaign_name == "V1"
    assert summary.total_missions_attempted == 16
    assert summary.successful_missions == 12
    assert summary.evaluations == []
    assert summary.metrics == {}
    assert summary.mission_snapshots == []
    assert summary.timestamp <= time.time()


# ---------------------------------------------------------------------------
# InjectedFault, ReproducibilityConfig, ScoringConfig
# ---------------------------------------------------------------------------


def test_injected_fault_fields():
    fault = InjectedFault(
        type="logic_error",
        location="app/service.py:23",
        description="Off-by-one in loop",
    )
    assert fault.type == "logic_error"
    assert "service.py" in fault.location


def test_reproducibility_config_defaults():
    repro = ReproducibilityConfig()
    assert repro.seed is None
    assert repro.fixed_dependency_versions == {}


def test_scoring_config_defaults():
    s = ScoringConfig()
    assert s.primary_metric == "independent_evaluator_pass"
