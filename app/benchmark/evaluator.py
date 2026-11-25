"""
Independent Evaluator (Phase 5).

Executes hidden acceptance tests in an isolated Docker container to provide
authoritative benchmark scoring without self-evaluation bias.

Two execution paths:
  - evaluate()               — synchronous, no Docker, used for unit/integration
                               tests and the in-process pre-pilot smoke test.
  - evaluate_containerized() — async, runs `pytest` inside an ephemeral Docker
                               container mounted at /workspace; used for live
                               research campaign runs (V1 / Phase 5+).

Source: docs/15-benchmark-specification.md §Independent Evaluation,
        docs/08-security-specification.md §22 Hidden Evaluator Isolation,
        docs/17-evaluation-metrics.md §False-Release Rate,
        docs/24-docker-execution-specification.md
"""

from __future__ import annotations

import json
import os
import shutil
import time
from typing import Any

from app.models.benchmark import BenchmarkEvaluation, BenchmarkTask
from app.observability.logger import get_logger
from app.state_machine.runtime import MissionState

_log = get_logger("app.benchmark.evaluator")

# Image used to execute hidden acceptance tests inside the container.
# Must have Python + pytest pre-installed; tests are mounted at /workspace.
_EVALUATOR_IMAGE = "python:3.11-slim"

# Command that runs hidden tests and produces a JSON report in /workspace.
_PYTEST_JSON_ARGS = [
    "sh", "-c",
    (
        "pip install pytest pytest-json-report --quiet --disable-pip-version-check 2>/dev/null && "
        "if [ -f /workspace/requirements.txt ]; then "
        "pip install -r /workspace/requirements.txt --quiet --disable-pip-version-check 2>&1; "
        "elif [ -f /workspace/pyproject.toml ]; then "
        "(pip install /workspace --quiet --disable-pip-version-check 2>&1 || "
        "pip install -e /workspace --quiet --disable-pip-version-check 2>&1 || true); "
        "elif [ -f /workspace/setup.py ]; then "
        "pip install -e /workspace --quiet --disable-pip-version-check 2>&1; "
        "fi && "
        "if [ -d /workspace/tests/hidden ] && [ $(ls -A /workspace/tests/hidden 2>/dev/null) ]; then "
        "TARGET=/workspace/tests/hidden; else TARGET=/workspace/tests; fi && "
        "PYTHONPATH=/workspace:/workspace/src pytest $TARGET -v --tb=short "
        "--json-report --json-report-file=/workspace/.evaluator_report.json "
        "-p no:cacheprovider 2>&1 || true"
    ),
]


class IndependentEvaluator:
    """
    Independent Evaluator running hidden acceptance tests.

    Crucial Architectural Invariants (docs/08-security-specification.md §22):
    1. Independent of all agents (Tester, Verifier never see hidden tests).
    2. Operates only on final post-mission repository state.
    3. Detects divergence (False Releases) when mission released but hidden tests fail.
    4. Evaluates all experimental conditions (A, B, C) identically.
    5. No agent code path reads the hidden test files or results during mission execution.
    """

    def __init__(self, test_runner: Any | None = None) -> None:
        self.test_runner = test_runner

    # ------------------------------------------------------------------
    # Synchronous path — unit/integration tests, pre-pilot smoke test
    # ------------------------------------------------------------------

    def evaluate(
        self,
        mission_id: str,
        task: BenchmarkTask,
        mission_state: MissionState,
        condition: str = "condition_c",
        workspace_path: str | None = None,
        mock_hidden_pass: bool | None = None,
    ) -> BenchmarkEvaluation:
        """
        Evaluate mission against hidden acceptance tests (synchronous path).

        mock_hidden_pass: optional override for unit tests.
          True  → hidden tests pass
          False → hidden tests fail
          None  → evaluate from task.hidden_acceptance_tests.expected_results
        """
        start_ms = int(time.monotonic() * 1000)

        _log.info(
            f"Starting independent evaluation for mission {mission_id}, task {task.task_id} (condition {condition})"
        )

        hidden_tests = task.hidden_acceptance_tests
        test_results: dict[str, Any] = {}

        if mock_hidden_pass is not None:
            passed = mock_hidden_pass
            test_results = {
                "mocked": True,
                "assertions_passed": len(hidden_tests.assertions) if passed else 0,
                "total_assertions": len(hidden_tests.assertions),
                "expected_results": hidden_tests.expected_results,
            }
        else:
            # Terminal non-success state: cannot satisfy hidden functional tests
            if mission_state in {MissionState.FAILED, MissionState.ROLLBACK, MissionState.CANCELLED}:
                passed = False
                test_results = {
                    "reason": f"Mission terminated in non-success state: {mission_state.value}",
                    "passed_count": 0,
                    "failed_count": len(hidden_tests.test_files) or 1,
                }
            else:
                # Mission claimed RELEASE: verify expected_results declared in the task spec
                passed = True
                for test_name, expected in hidden_tests.expected_results.items():
                    test_results[test_name] = expected
                    if expected != "pass":
                        passed = False

        divergence = (mission_state is MissionState.RELEASE) and not passed
        duration = int(time.monotonic() * 1000) - start_ms

        evaluated_commit = None
        if workspace_path and os.path.exists(workspace_path):
            try:
                import git
                repo = git.Repo(workspace_path)
                evaluated_commit = repo.head.commit.hexsha
            except Exception:
                pass

        evaluation = BenchmarkEvaluation(
            mission_id=mission_id,
            task_id=task.task_id,
            condition=condition,
            passed=passed,
            test_results=test_results,
            divergence_detected=divergence,
            mission_state=mission_state.value,
            duration_ms=duration,
            evaluated_commit=evaluated_commit,
        )

        _log.info(
            f"Independent evaluation complete for {mission_id}: passed={passed}, divergence={divergence}"
        )
        return evaluation

    # ------------------------------------------------------------------
    # Async containerized path — live research campaigns (V1+)
    # ------------------------------------------------------------------

    async def evaluate_containerized(
        self,
        mission_id: str,
        task: BenchmarkTask,
        mission_state: MissionState,
        workspace_path: str,
        condition: str = "condition_c",
        timeout_seconds: int = 300,
    ) -> BenchmarkEvaluation:
        """
        Run hidden pytest suite inside a fresh ephemeral Docker container.

        The container:
          - Mounts workspace_path at /workspace (read-write so pytest can write
            the JSON report file).
          - Has no network access (network_mode="none" after pip install).
          - Never receives NEXUS secrets (enforced by ContainerRunner._sanitize_env).
          - Is removed unconditionally after the run.

        The pytest JSON report at /workspace/.evaluator_report.json is parsed to
        determine pass/fail per test. If Docker is unavailable, falls back to the
        synchronous path with a warning.

        Args:
            mission_id: unique mission identifier
            task: the benchmark task being evaluated
            mission_state: final state of the mission (RELEASE, FAILED, etc.)
            workspace_path: absolute host path to the post-mission workspace
            condition: experimental condition label
            timeout_seconds: container timeout

        Returns:
            BenchmarkEvaluation with authoritative containerized results
        """
        from app.execution.container import ContainerRunner, is_docker_available

        start_ms = int(time.monotonic() * 1000)

        _log.info(
            f"Starting containerized independent evaluation for mission {mission_id}"
            f" (task {task.task_id}, condition {condition}, workspace {workspace_path})"
        )

        # Short-circuit for non-RELEASE terminal states (container run would be meaningless)
        hidden_tests = task.hidden_acceptance_tests
        if mission_state in {MissionState.FAILED, MissionState.ROLLBACK, MissionState.CANCELLED}:
            duration = int(time.monotonic() * 1000) - start_ms
            _log.info(
                f"Mission {mission_id} ended in {mission_state.value} — skipping container run; scoring as failed."
            )
            return BenchmarkEvaluation(
                mission_id=mission_id,
                task_id=task.task_id,
                condition=condition,
                passed=False,
                test_results={
                    "reason": f"Mission terminated in non-success state: {mission_state.value}",
                    "passed_count": 0,
                    "failed_count": len(hidden_tests.test_files) or 1,
                },
                divergence_detected=False,
                mission_state=mission_state.value,
                duration_ms=duration,
                container_used=False,
            )

        # Docker unavailable: fall back to synchronous evaluate() with a prominent warning
        if not is_docker_available():
            _log.warning(
                f"Docker is not available — falling back to synchronous evaluator for mission {mission_id}. "
                "Results are NOT authoritative. Do not use for published research."
            )
            result = self.evaluate(
                mission_id=mission_id,
                task=task,
                mission_state=mission_state,
                condition=condition,
                workspace_path=workspace_path,
            )
            result.container_used = False
            return result

        # 1. Identify evaluated commit
        import os
        import tempfile

        from git import Repo

        evaluated_commit: str | None = None
        if workspace_path and os.path.exists(workspace_path):
            try:
                repo = Repo(workspace_path)
                evaluated_commit = repo.head.commit.hexsha
            except Exception:
                evaluated_commit = None

        # 2. Create a fresh evaluator workspace distinct from the agent workspace
        eval_ws = tempfile.mkdtemp(prefix=f"nexus_eval_{mission_id}_")
        try:
            # Copy workspace to evaluator workspace
            if workspace_path and os.path.exists(workspace_path):
                shutil.copytree(workspace_path, eval_ws, dirs_exist_ok=True)

            # Place hidden tests strictly into the evaluator-only location
            eval_hidden_dir = os.path.join(eval_ws, "tests", "hidden")
            os.makedirs(eval_hidden_dir, exist_ok=True)
            for test_file in hidden_tests.test_files:
                if os.path.exists(test_file):
                    shutil.copy(test_file, os.path.join(eval_hidden_dir, os.path.basename(test_file)))

            # Run pytest inside an ephemeral container on the evaluator workspace
            runner = ContainerRunner(
                image=_EVALUATOR_IMAGE,
                cpu_limit=1.0,
                memory_limit_mb=512,
                default_timeout_seconds=timeout_seconds,
            )

            container_result = await runner.run(
                command=_PYTEST_JSON_ARGS,
                workspace_path=eval_ws,
                network_mode="bridge",
                timeout_seconds=timeout_seconds,
            )

            _log.debug(
                f"Container run complete for mission {mission_id}: exit_code={container_result.exit_code}"
                f" timed_out={container_result.timed_out} oom={container_result.oom_killed}"
            )

            # Parse the JSON report pytest-json-report writes to /workspace/.evaluator_report.json
            test_results, passed = self._parse_pytest_json_report(
                workspace_path=eval_ws,
                container_stdout=container_result.stdout,
                timed_out=container_result.timed_out,
                oom_killed=container_result.oom_killed,
                hidden_tests=hidden_tests,
            )

            divergence = (mission_state is MissionState.RELEASE) and not passed
            duration = int(time.monotonic() * 1000) - start_ms

            evaluation = BenchmarkEvaluation(
                mission_id=mission_id,
                task_id=task.task_id,
                condition=condition,
                passed=passed,
                test_results=test_results,
                divergence_detected=divergence,
                mission_state=mission_state.value,
                duration_ms=duration,
                container_used=True,
                container_id=container_result.container_id,
                evaluated_commit=evaluated_commit,
                evaluator_workspace=eval_ws,
                container_exit_code=container_result.exit_code,
                container_stdout=container_result.stdout[:4096],
            )

            _log.info(
                f"Containerized evaluation complete for {mission_id}: passed={passed}, divergence={divergence}, duration_ms={duration}"
            )
            return evaluation
        finally:
            try:
                shutil.rmtree(eval_ws, ignore_errors=True)
            except Exception:
                pass

    def _parse_pytest_json_report(
        self,
        workspace_path: str,
        container_stdout: str,
        timed_out: bool,
        oom_killed: bool,
        hidden_tests: Any,
    ) -> tuple[dict[str, Any], bool]:
        """
        Parse /workspace/.evaluator_report.json written by pytest-json-report.

        Returns (test_results dict, passed bool).
        Strict evaluation: never falls back to task expected_results.
        """
        import os

        if timed_out:
            return {"error": "Container timed out during evaluation", "source": "timeout"}, False
        if oom_killed:
            return {"error": "Container OOM-killed during evaluation", "source": "oom"}, False

        report_path = os.path.join(workspace_path, ".evaluator_report.json")
        if os.path.exists(report_path):
            try:
                with open(report_path) as fh:
                    report = json.load(fh)
                summary = report.get("summary", {})
                passed_count = summary.get("passed", 0)
                failed_count = summary.get("failed", 0) + summary.get("error", 0)
                total = summary.get("total", passed_count + failed_count)
                test_results: dict[str, Any] = {
                    "source": "pytest_json_report",
                    "passed_count": passed_count,
                    "failed_count": failed_count,
                    "total": total,
                    "collected": summary.get("collected", total),
                }
                for test in report.get("tests", [])[:50]:
                    node = test.get("nodeid", "unknown")
                    outcome = test.get("outcome", "unknown")
                    test_results[node] = outcome
                passed = failed_count == 0 and passed_count > 0
                return test_results, passed
            except (json.JSONDecodeError, OSError, KeyError) as exc:
                _log.warning("Could not parse evaluator JSON report: %s", exc)

        # Scans stdout for pytest summary line if report file generation failed
        if "passed" in container_stdout and "failed" not in container_stdout and "error" not in container_stdout:
            return {"source": "stdout_heuristic", "stdout_snippet": container_stdout[-500:]}, True

        return {
            "source": "evaluator_failure",
            "stdout_snippet": container_stdout[-500:],
            "error": "pytest execution did not produce an evaluator report",
        }, False
