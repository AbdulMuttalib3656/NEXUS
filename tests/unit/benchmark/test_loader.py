"""
Unit tests for BenchmarkLoader (Phase 5).
Source: docs/15-benchmark-specification.md §Task Loading,
        docs/08-security-specification.md §22
"""

import json

import pytest

from app.benchmark.loader import (
    TaskLoadError,
    get_for_agent,
    get_for_evaluator,
    load_all_tasks,
    load_task,
    parse_task_dict,
)
from app.models.benchmark import BenchmarkTask, TaskCategory, TaskMode

# ---------------------------------------------------------------------------
# parse_task_dict — validation
# ---------------------------------------------------------------------------

MINIMAL_VALID = {
    "task_id": "V1-FEAT-01",
    "name": "Add JWT Auth",
    "category": "feature",
    "complexity_level": 2,
    "mode": "existing_repo",
    "acceptance_criteria": ["Endpoint returns 401 for missing token", "Valid token returns 200"],
    "hidden_acceptance_tests": {
        "test_files": ["tests/hidden/test_jwt_eval.py"],
        "expected_results": {"test_jwt_auth": "pass"},
        "assertions": ["assert response.status_code == 401"],
    },
}


def test_parse_minimal_valid_task():
    task = parse_task_dict(MINIMAL_VALID)
    assert task.task_id == "V1-FEAT-01"
    assert task.category == TaskCategory.FEATURE
    assert task.mode == TaskMode.EXISTING_REPO
    assert len(task.acceptance_criteria) == 2


def test_parse_missing_required_field_raises():
    for missing_field in ("task_id", "name", "category", "complexity_level", "acceptance_criteria"):
        data = {**MINIMAL_VALID}
        del data[missing_field]
        with pytest.raises(TaskLoadError, match="missing required fields"):
            parse_task_dict(data)


def test_parse_invalid_category_raises():
    data = {**MINIMAL_VALID, "category": "not_a_category"}
    with pytest.raises(TaskLoadError, match="Invalid task category"):
        parse_task_dict(data)


def test_parse_invalid_mode_raises():
    data = {**MINIMAL_VALID, "mode": "bad_mode"}
    with pytest.raises(TaskLoadError, match="Invalid task mode"):
        parse_task_dict(data)


def test_parse_complexity_cast_to_int():
    data = {**MINIMAL_VALID, "complexity_level": "3"}
    task = parse_task_dict(data)
    assert task.complexity_level == 3
    assert isinstance(task.complexity_level, int)


def test_parse_hidden_tests_populated():
    task = parse_task_dict(MINIMAL_VALID)
    assert task.hidden_acceptance_tests.test_files == ["tests/hidden/test_jwt_eval.py"]
    assert task.hidden_acceptance_tests.expected_results["test_jwt_auth"] == "pass"
    assert len(task.hidden_acceptance_tests.assertions) == 1


def test_parse_hidden_tests_default_empty():
    data = {k: v for k, v in MINIMAL_VALID.items() if k != "hidden_acceptance_tests"}
    task = parse_task_dict(data)
    assert task.hidden_acceptance_tests.test_files == []
    assert task.hidden_acceptance_tests.expected_results == {}


def test_parse_injected_faults_parsed():
    data = {
        **MINIMAL_VALID,
        "injected_faults": [
            {"type": "logic_error", "location": "app/foo.py:10", "description": "Wrong operator"}
        ],
    }
    task = parse_task_dict(data)
    assert len(task.injected_faults) == 1
    assert task.injected_faults[0].type == "logic_error"


# ---------------------------------------------------------------------------
# load_task — file-based loading
# ---------------------------------------------------------------------------

def test_load_task_by_filename_stem(tmp_path):
    task_file = tmp_path / "my_task.json"
    task_file.write_text(json.dumps(MINIMAL_VALID), encoding="utf-8")
    task = load_task(task_file)
    assert task.task_id == "V1-FEAT-01"


def test_load_task_by_id_in_default_dir():
    """Load using the canonical task-ID stem 'v1_feat_01'."""
    task = load_task("v1_feat_01")
    assert task.task_id == "V1-FEAT-01"


def test_load_task_missing_raises(tmp_path):
    with pytest.raises(TaskLoadError, match="not found"):
        load_task("non_existent_task_xyz_999")


def test_load_task_malformed_json_raises(tmp_path):
    bad_json = tmp_path / "bad.json"
    bad_json.write_text("{invalid json!!!", encoding="utf-8")
    with pytest.raises(TaskLoadError, match="Malformed JSON"):
        load_task(bad_json)


# ---------------------------------------------------------------------------
# load_all_tasks — directory scan
# ---------------------------------------------------------------------------

def test_load_all_tasks_returns_18():
    tasks = load_all_tasks()
    assert len(tasks) >= 18, f"Expected >=18 V1 tasks, got {len(tasks)}"


def test_load_all_tasks_all_categories_covered():
    tasks = load_all_tasks()
    categories = {t.category for t in tasks}
    expected = {
        TaskCategory.FEATURE, TaskCategory.BUGFIX, TaskCategory.API_MODIFICATION,
        TaskCategory.VALIDATION, TaskCategory.TEST_REPAIR, TaskCategory.CONFIG_CHANGE,
        TaskCategory.DEPENDENCY_CHANGE, TaskCategory.DEPLOYMENT_FAILURE,
        TaskCategory.RUNTIME_FAILURE, TaskCategory.REGRESSION_RECOVERY,
        TaskCategory.CROSS_PHASE_FAILURE,
    }
    assert expected.issubset(categories), f"Missing categories: {expected - categories}"


def test_load_all_tasks_empty_dir(tmp_path):
    tasks = load_all_tasks(tmp_path)
    assert tasks == []


def test_load_all_tasks_nonexistent_dir(tmp_path):
    tasks = load_all_tasks(tmp_path / "no_such_dir")
    assert tasks == []


def test_load_all_tasks_unique_task_ids():
    tasks = load_all_tasks()
    ids = [t.task_id for t in tasks]
    assert len(ids) == len(set(ids)), f"Duplicate task IDs found: {ids}"


def test_load_all_tasks_complexity_in_valid_range():
    tasks = load_all_tasks()
    for t in tasks:
        assert 1 <= t.complexity_level <= 5, (
            f"Task {t.task_id} has invalid complexity level {t.complexity_level}"
        )


# ---------------------------------------------------------------------------
# get_for_agent — isolation contract
# ---------------------------------------------------------------------------

def test_get_for_agent_strips_hidden_tests():
    task = load_task("v1_feat_01")
    agent_ctx = get_for_agent(task)
    assert "hidden_acceptance_tests" not in agent_ctx
    assert "ground_truth" not in agent_ctx


def test_get_for_agent_contains_public_fields():
    task = load_task("v1_feat_01")
    agent_ctx = get_for_agent(task)
    for key in ("task_id", "name", "category", "complexity_level", "mode",
                "mission_description", "acceptance_criteria"):
        assert key in agent_ctx, f"Missing public field in agent context: {key}"


def test_get_for_agent_by_id_string():
    ctx = get_for_agent("v1_feat_01")
    assert ctx["task_id"] == "V1-FEAT-01"
    assert "hidden_acceptance_tests" not in ctx


def test_get_for_agent_no_test_file_paths_leaked(tmp_path):
    """Hidden test file paths must not appear anywhere in agent context."""
    data = {
        **MINIMAL_VALID,
        "hidden_acceptance_tests": {
            "test_files": ["benchmarks/hidden/super_secret_eval.py"],
            "expected_results": {},
            "assertions": [],
        },
    }
    task_file = tmp_path / "task.json"
    task_file.write_text(json.dumps(data), encoding="utf-8")
    task = load_task(task_file)
    ctx_str = str(get_for_agent(task))
    assert "super_secret_eval.py" not in ctx_str


# ---------------------------------------------------------------------------
# get_for_evaluator — full task returned
# ---------------------------------------------------------------------------

def test_get_for_evaluator_returns_benchmark_task():
    task = load_task("v1_feat_01")
    full = get_for_evaluator(task)
    assert isinstance(full, BenchmarkTask)
    assert full.task_id == task.task_id


def test_get_for_evaluator_has_hidden_tests():
    task = load_task("v1_feat_01")
    full = get_for_evaluator(task)
    assert len(full.hidden_acceptance_tests.test_files) >= 1


def test_get_for_evaluator_by_id_string():
    full = get_for_evaluator("v1_feat_01")
    assert full.hidden_acceptance_tests is not None
