"""
Benchmark task loader with strict Hidden Evaluator isolation (Phase 5).

Source: docs/15-benchmark-specification.md, docs/08-security-specification.md §22
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.models.benchmark import (
    BenchmarkTask,
    GroundTruth,
    HiddenAcceptanceTests,
    InjectedFault,
    ReproducibilityConfig,
    ScoringConfig,
    TaskCategory,
    TaskMode,
)

DEFAULT_TASKS_DIR = Path(__file__).resolve().parent.parent.parent / "benchmarks" / "tasks"


class TaskLoadError(Exception):
    """Raised when a benchmark task file is malformed or invalid."""


def parse_task_dict(data: dict[str, Any]) -> BenchmarkTask:
    """Validate and parse raw task JSON into a BenchmarkTask."""
    required = ["task_id", "name", "category", "complexity_level", "mode", "acceptance_criteria"]
    missing = [f for f in required if f not in data]
    if missing:
        raise TaskLoadError(f"Task definition missing required fields: {missing}")

    try:
        category = TaskCategory(data["category"])
    except ValueError as exc:
        raise TaskLoadError(f"Invalid task category '{data.get('category')}': {exc}") from exc

    try:
        mode = TaskMode(data.get("mode", "existing_repo"))
    except ValueError as exc:
        raise TaskLoadError(f"Invalid task mode '{data.get('mode')}': {exc}") from exc

    def _parse_fault(f: dict[str, Any]) -> InjectedFault:
        """
        Parse an injected_fault entry, tolerating both field naming conventions:
          - Compact:  {"type": ..., "location": ..., "description": ...}
          - Extended: {"fault_type": ..., "injection_point": ..., "description": ...}
        """
        fault_type = f.get("type") or f.get("fault_type") or "unknown"
        location = f.get("location") or f.get("injection_point") or f.get("fault_id") or "unknown"
        description = f.get("description") or f.get("fault_id") or fault_type
        return InjectedFault(type=fault_type, location=location, description=description)

    injected = [_parse_fault(f) for f in data.get("injected_faults", [])]


    hidden_raw = data.get("hidden_acceptance_tests", {})
    hidden = HiddenAcceptanceTests(
        test_files=hidden_raw.get("test_files", []),
        expected_results=hidden_raw.get("expected_results", {}),
        assertions=hidden_raw.get("assertions", []),
    )

    gt_raw = data.get("ground_truth", {})
    ground_truth = GroundTruth(
        expected_outcome=gt_raw.get("expected_outcome", "release"),
        notes=gt_raw.get("notes", ""),
    )

    repro_raw = data.get("reproducibility", {})
    repro = ReproducibilityConfig(
        seed=repro_raw.get("seed"),
        fixed_dependency_versions=repro_raw.get("fixed_dependency_versions", {}),
    )

    scoring_raw = data.get("scoring", {})
    scoring = ScoringConfig(
        primary_metric=scoring_raw.get("primary_metric", "independent_evaluator_pass"),
        notes=scoring_raw.get("notes", ""),
    )

    return BenchmarkTask(
        task_id=data["task_id"],
        name=data["name"],
        category=category,
        complexity_level=int(data["complexity_level"]),
        mode=mode,
        mission_description=data.get("mission_description", data["name"]),
        acceptance_criteria=list(data["acceptance_criteria"]),
        initial_repository_state=data.get("initial_repository_state", {}),
        injected_faults=injected,
        hidden_acceptance_tests=hidden,
        ground_truth=ground_truth,
        reproducibility=repro,
        scoring=scoring,
    )


def load_task(path_or_id: str | Path) -> BenchmarkTask:
    """Load a benchmark task from file path or by task ID."""
    p = Path(path_or_id)
    if not p.exists():
        # Try looking up in DEFAULT_TASKS_DIR
        candidate = DEFAULT_TASKS_DIR / f"{path_or_id}.json"
        if candidate.exists():
            p = candidate
        else:
            # Search by task_id in DEFAULT_TASKS_DIR
            matching = [f for f in DEFAULT_TASKS_DIR.glob("*.json") if f.stem.lower() == str(path_or_id).lower()]
            if matching:
                p = matching[0]
            else:
                raise TaskLoadError(f"Benchmark task file '{path_or_id}' not found")

    try:
        content = json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise TaskLoadError(f"Malformed JSON in task file '{p}': {exc}") from exc

    return parse_task_dict(content)


def load_all_tasks(tasks_dir: str | Path | None = None) -> list[BenchmarkTask]:
    """Load and validate all benchmark task files from directory."""
    d = Path(tasks_dir) if tasks_dir else DEFAULT_TASKS_DIR
    if not d.exists():
        return []

    tasks: list[BenchmarkTask] = []
    for f in sorted(d.glob("*.json")):
        tasks.append(load_task(f))
    return tasks


def get_for_agent(task_or_id: BenchmarkTask | str | Path) -> dict[str, Any]:
    """
    Produce agent-safe context dictionary.

    CRITICAL SECURITY INVARIANT:
    hidden_acceptance_tests and ground_truth are STRIPPED completely.
    Source: docs/08-security-specification.md §22
    """
    task = task_or_id if isinstance(task_or_id, BenchmarkTask) else load_task(task_or_id)
    return task.to_agent_dict()


def get_for_evaluator(task_or_id: BenchmarkTask | str | Path) -> BenchmarkTask:
    """
    Provide complete BenchmarkTask including hidden acceptance tests.

    Exclusively called by the Independent Evaluator.
    """
    return task_or_id if isinstance(task_or_id, BenchmarkTask) else load_task(task_or_id)
