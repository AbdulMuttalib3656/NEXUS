#!/usr/bin/env python3
"""
NEXUS Pre-Flight Validation Script -- run before authorizing the live research pilot.

Checks (in order):
  1.  Environment variables (.env loaded, GROQ_API_KEY present and non-empty)
  2.  Docker daemon reachable
  3.  All benchmark task files load without errors
  4.  Hidden acceptance test files exist on disk
  5.  Budget enforcement: reject missions exceeding per-mission LLM call cap
  6.  Secret leakage guard: GROQ_API_KEY must NOT enter a container env
  7.  IndependentEvaluator synchronous divergence detection works
  8.  Fault injector loads and phase-boundary classifier runs correctly
  9.  Telemetry collector accepts all event types without crashing
  10. Docker container execution (actually runs a container)

Exits 0 if ALL checks pass.
Exits 1 if ANY check fails -- with details on what failed and what to do.

Usage:
    python scripts/preflight_validation.py

DO NOT run this inside the automated test suite. Run manually before a live campaign.
"""
from __future__ import annotations

import asyncio
import os
import sys
import time
import traceback
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

# Allow import from project root
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


# ---------------------------------------------------------------------------
# Result tracking
# ---------------------------------------------------------------------------

@dataclass
class CheckResult:
    name: str
    passed: bool
    detail: str = ""
    elapsed_ms: int = 0


@dataclass
class PreFlightReport:
    checks: list[CheckResult] = field(default_factory=list)

    def add(self, result: CheckResult) -> None:
        self.checks.append(result)
        status = "PASS" if result.passed else "FAIL"
        elapsed = f" ({result.elapsed_ms}ms)" if result.elapsed_ms else ""
        marker = "[OK]" if result.passed else "[!!]"
        print(f"  {marker} {status}  {result.name}{elapsed}")
        if result.detail:
            for line in result.detail.strip().splitlines():
                print(f"       {line}")

    @property
    def all_passed(self) -> bool:
        return all(c.passed for c in self.checks)

    @property
    def failed_checks(self) -> list[CheckResult]:
        return [c for c in self.checks if not c.passed]


async def _run(name: str, coro_fn: Callable) -> CheckResult:  # type: ignore[type-arg]
    t0 = time.monotonic()
    try:
        passed, detail = await coro_fn()
    except Exception as exc:  # noqa: BLE001
        passed = False
        detail = f"Unexpected exception: {exc}\n{traceback.format_exc()}"
    return CheckResult(
        name=name, passed=passed, detail=detail,
        elapsed_ms=int((time.monotonic() - t0) * 1000),
    )


# ---------------------------------------------------------------------------
# Individual checks — all async for consistency
# ---------------------------------------------------------------------------

async def check_env() -> tuple[bool, str]:
    """Verify .env is loaded and GROQ_API_KEY is configured."""
    try:
        from dotenv import load_dotenv  # type: ignore[import]
        load_dotenv()
    except ImportError:
        pass  # python-dotenv optional; env may be set externally

    key = os.getenv("GROQ_API_KEY", "")
    if not key:
        return False, (
            "GROQ_API_KEY is not set.\n"
            "Action: ensure .env contains GROQ_API_KEY=<your-key> and re-run."
        )
    if len(key) < 8 or "xxxxxxx" in key.lower():
        return False, f"GROQ_API_KEY looks like a placeholder: '{key[:12]}...'"
    return True, f"GROQ_API_KEY present ({len(key)} chars, prefix '{key[:6]}...')"


async def check_docker() -> tuple[bool, str]:
    """Verify Docker daemon is reachable."""
    from app.execution.container import is_docker_available
    if is_docker_available():
        return True, "Docker daemon reachable (ping succeeded)"
    return False, (
        "Docker daemon is not reachable.\n"
        "Action: start Docker Desktop (Linux engine) and re-run."
    )


async def check_docker_run() -> tuple[bool, str]:
    """Verify Docker can actually spin up and run a container."""
    from app.execution.container import ContainerRunner, is_docker_available
    if not is_docker_available():
        return False, "Docker unavailable -- cannot run container test"
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        runner = ContainerRunner(default_timeout_seconds=60)
        result = await runner.run(
            command=["python3", "-c", "print('nexus-preflight-ok')"],
            workspace_path=tmp,
            network_mode="none",
        )
    if "nexus-preflight-ok" in result.stdout:
        return True, f"Container executed successfully (exit_code={result.exit_code})"
    return False, (
        f"Container run did not produce expected output.\n"
        f"stdout={result.stdout!r}  stderr={result.stderr!r}  exit_code={result.exit_code}"
    )


async def check_task_loading() -> tuple[bool, str]:
    """Load all benchmark task files and validate they parse cleanly."""
    from app.benchmark.loader import TaskLoadError, load_all_tasks
    try:
        tasks = load_all_tasks()
    except TaskLoadError as exc:
        return False, f"Task load error: {exc}"

    if not tasks:
        return False, (
            "No benchmark task files found in benchmarks/tasks/.\n"
            "Action: run  python scripts/update_task_manifests.py  first."
        )

    errors = []
    for t in tasks:
        if not t.acceptance_criteria:
            errors.append(f"{t.task_id}: no acceptance_criteria")
        if not t.hidden_acceptance_tests.test_files:
            errors.append(f"{t.task_id}: no hidden test files declared")
    if errors:
        return False, "\n".join(errors)

    return True, f"Loaded {len(tasks)} task(s), all valid"


async def check_hidden_test_files() -> tuple[bool, str]:
    """Verify declared hidden test files exist on disk."""
    from app.benchmark.loader import load_all_tasks
    tasks = load_all_tasks()
    root = Path(__file__).resolve().parent.parent

    missing: list[str] = []
    for t in tasks:
        for tf in t.hidden_acceptance_tests.test_files:
            if not (root / tf).exists():
                missing.append(f"{t.task_id}: {tf}")

    if missing:
        return False, (
            f"{len(missing)} hidden test file(s) missing from disk:\n"
            + "\n".join(f"  - {m}" for m in missing[:10])
            + ("\n  ... (truncated)" if len(missing) > 10 else "")
            + "\nAction: run  python scripts/setup_benchmark_repos.py  first."
        )

    total = sum(len(t.hidden_acceptance_tests.test_files) for t in tasks)
    return True, f"{total} hidden test file(s) verified on disk across {len(tasks)} task(s)"


async def check_budget_enforcement() -> tuple[bool, str]:
    """Verify CallBudgetManager rejects calls beyond the per-mission cap."""
    from app.llm.budget import BudgetExceededError, CallBudgetManager

    mgr = CallBudgetManager(max_mission_calls=2, max_campaign_calls=100, max_missions=10)
    await mgr.start_mission("preflight-budget-test")

    # First 2 calls should succeed
    for i in range(2):
        try:
            await mgr.check_and_consume_call("preflight-budget-test")
        except BudgetExceededError as exc:
            return False, f"Budget rejected call {i+1}/2 prematurely: {exc}"

    # 3rd call must be rejected (limit = 2)
    try:
        await mgr.check_and_consume_call("preflight-budget-test")
        return False, (
            "Budget enforcer FAILED to reject call 3 of 2 (max_mission_calls=2).\n"
            "The hard budget limit is not enforced -- DO NOT run the live pilot."
        )
    except BudgetExceededError as exc:
        return True, f"Budget enforcement correct -- call 3/2 rejected as expected: {exc}"


async def check_secret_leakage_guard() -> tuple[bool, str]:
    """Verify ContainerRunner refuses to inject GROQ_API_KEY into a container."""
    try:
        from app.execution.container import (
            ContainerSecurityError,  # type: ignore[attr-defined]
            _sanitize_env,  # type: ignore[attr-defined]
        )
    except ImportError as exc:
        return False, f"Could not import security primitives: {exc}"

    try:
        _sanitize_env({"GROQ_API_KEY": "sk-test-secret", "SAFE_VAR": "hello"})
        return False, (
            "CRITICAL: Secret leakage guard did NOT raise ContainerSecurityError.\n"
            "GROQ_API_KEY would have been injected into the container -- ABORT PILOT."
        )
    except ContainerSecurityError:
        return True, "Leakage guard correctly raised ContainerSecurityError"


async def check_evaluator_divergence() -> tuple[bool, str]:
    """Verify the Independent Evaluator detects false releases."""
    from app.benchmark.evaluator import IndependentEvaluator
    from app.models.benchmark import (
        BenchmarkTask,
        GroundTruth,
        HiddenAcceptanceTests,
        TaskCategory,
        TaskMode,
    )
    from app.state_machine.runtime import MissionState

    task = BenchmarkTask(
        task_id="PREFLIGHT-DIV-CHECK",
        name="Pre-flight divergence check",
        category=TaskCategory.BUGFIX,
        complexity_level=1,
        mode=TaskMode.EXISTING_REPO,
        mission_description="Synthetic task",
        acceptance_criteria=["visible criterion"],
        hidden_acceptance_tests=HiddenAcceptanceTests(
            test_files=["tests/hidden/synthetic.py"],
            expected_results={"test_hidden": "fail"},
            assertions=["hidden_not_met"],
        ),
        ground_truth=GroundTruth(expected_outcome="failed"),
    )
    ev = IndependentEvaluator()

    # RELEASE + hidden tests fail => divergence_detected must be True
    r1 = ev.evaluate(
        mission_id="preflight-div-001",
        task=task,
        mission_state=MissionState.RELEASE,
        mock_hidden_pass=False,
    )
    if not r1.divergence_detected:
        return False, (
            "Evaluator did NOT detect divergence for RELEASE + hidden=fail.\n"
            f"passed={r1.passed}  divergence_detected={r1.divergence_detected}"
        )

    # FAILED + hidden tests fail => no divergence (mission honestly failed)
    r2 = ev.evaluate(
        mission_id="preflight-div-002",
        task=task,
        mission_state=MissionState.FAILED,
        mock_hidden_pass=False,
    )
    if r2.divergence_detected:
        return False, "Evaluator incorrectly flagged divergence for a FAILED mission"

    return True, "Divergence detection correct: false-release detected; FAILED not flagged"


async def check_fault_injector() -> tuple[bool, str]:
    """Verify FaultInjector and PhaseBoundaryClassifier initialise and classify correctly."""
    from app.benchmark.faults import (
        ClassificationStatus,
        ControlledFaultDefinition,
        FaultInjector,
        FaultStratum,
        PhaseBoundaryClassifier,
    )
    from app.state_machine.runtime import MissionState

    fault = ControlledFaultDefinition(
        fault_id="PREFLIGHT-FAULT-001",
        fault_type=FaultStratum.TEST_FAILURE_AFTER_IMPLEMENTATION,
        origin_phase=MissionState.IMPLEMENT,
        detection_phase=MissionState.TEST,
        injection_point="app/service.py:42",
        injection_method="test_failure_after_implementation",
        expected_observable_evidence={"passed_count": 0, "failed_count": 1},
        description="Deliberate regression for pre-flight check",
    )

    injector = FaultInjector(fault_definitions=[fault])
    retrieved = injector.get_fault_for_task("PREFLIGHT-FAULT-001")
    if retrieved is None:
        return False, "FaultInjector.get_fault_for_task returned None for a registered fault"

    status, reason = PhaseBoundaryClassifier.classify(
        origin_phase=MissionState.IMPLEMENT,
        detection_phase=MissionState.TEST,
    )
    if status != ClassificationStatus.PHASE_BOUNDARY:
        return False, (
            f"PhaseBoundaryClassifier incorrectly classified IMPLEMENT->TEST as '{status}'. "
            f"Expected PHASE_BOUNDARY. Reason: {reason}"
        )

    return True, (
        f"FaultInjector: retrieved fault '{retrieved.fault_id}'. "
        f"Classifier: IMPLEMENT->TEST correctly classified as {status.value}."
    )


async def check_telemetry_collector() -> tuple[bool, str]:
    """Verify MissionTelemetryCollector records all event types."""
    from app.telemetry.collector import MissionTelemetryCollector

    tc = MissionTelemetryCollector(
        mission_id="preflight-tel-test",
        task_id="PREFLIGHT-TEL",
        condition="condition_c",
    )

    tc.record_llm_call({"model": "test-model", "tokens_in": 100, "tokens_out": 50, "step": 1})
    tc.record_tool_call(
        tool_name="read_file",
        arguments={"path": "/workspace/app/main.py"},
        success=True,
        latency_ms=12.5,
        permission_granted=True,
    )
    tc.record_transition(
        from_state="PLAN",
        to_state="IMPLEMENT",
        reason="Plan accepted",
        evidence=None,
        accepted=True,
    )

    n_llm = len(tc.telemetry.llm_calls)
    n_tool = len(tc.telemetry.tool_calls)
    n_trans = len(tc.telemetry.transitions)

    if n_llm != 1:
        return False, f"Expected 1 LLM call recorded, got {n_llm}"
    if n_tool != 1:
        return False, f"Expected 1 tool call recorded, got {n_tool}"
    if n_trans != 1:
        return False, f"Expected 1 transition recorded, got {n_trans}"

    return True, (
        f"MissionTelemetryCollector OK -- "
        f"llm_calls={n_llm}, tool_calls={n_tool}, transitions={n_trans}"
    )


# ---------------------------------------------------------------------------
# Main runner
# ---------------------------------------------------------------------------

async def main() -> int:
    report = PreFlightReport()
    print()
    print("=" * 68)
    print("  NEXUS PRE-FLIGHT VALIDATION")
    print("  DO NOT START THE LIVE PILOT UNTIL ALL CHECKS PASS")
    print("=" * 68)
    print()

    checks: list[tuple[str, Callable]] = [  # type: ignore[type-arg]
        ("1.  Environment variables",           check_env),
        ("2.  Docker daemon reachable",         check_docker),
        ("3.  Benchmark task loading",          check_task_loading),
        ("4.  Hidden test files on disk",       check_hidden_test_files),
        ("5.  Budget enforcement",              check_budget_enforcement),
        ("6.  Secret leakage guard",            check_secret_leakage_guard),
        ("7.  Evaluator divergence detection",  check_evaluator_divergence),
        ("8.  Fault injector + classifier",     check_fault_injector),
        ("9.  Telemetry collector",             check_telemetry_collector),
        ("10. Docker container execution",      check_docker_run),
    ]

    for name, fn in checks:
        report.add(await _run(name, fn))

    print()
    print("=" * 68)
    total = len(report.checks)
    passed = sum(1 for c in report.checks if c.passed)
    print(f"  RESULT: {passed}/{total} checks passed")

    if report.all_passed:
        print()
        print("  ALL CHECKS PASSED -- system is READY FOR FEASIBILITY PILOT.")
        print("  Next steps:")
        print("    1. Update PROJECT_STATE.md phase to READY_FOR_PILOT.")
        print("    2. Obtain human sign-off (see AGENTS.md Phase Completion Checklist).")
        print("    3. Authorize the live campaign.\n")
        return 0
    else:
        print(f"\n  {len(report.failed_checks)} check(s) FAILED -- do NOT start the pilot.\n")
        for fc in report.failed_checks:
            print(f"  FAILED: {fc.name}")
            if fc.detail:
                for line in fc.detail.strip().splitlines():
                    print(f"    {line}")
            print()
        return 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
