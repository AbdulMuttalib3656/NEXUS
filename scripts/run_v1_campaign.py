"""
V1 Campaign Execution Script (Phase 5).

Runs all 18 V1 benchmark tasks under Condition C (NEXUS) using a
deterministic state-aware LLM stub, collects BenchmarkEvaluation
records, computes the comprehensive metrics report, and writes the
results to benchmarks/v1_results.json and benchmarks/v1_metrics_report.md.

A separate false-release injection (not part of the 18-task corpus) is
run afterward to verify Independent Evaluator divergence detection.

Execution:
    uv run python scripts/run_v1_campaign.py

Source: docs/15-benchmark-specification.md, docs/17-evaluation-metrics.md
"""

from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path
from typing import Any

from app.benchmark.evaluator import IndependentEvaluator
from app.benchmark.loader import load_all_tasks
from app.benchmark.runner import (
    FALSE_RELEASE_INJECTION_TASK_ID,
    V1BenchmarkRunner,
    build_false_release_injection_task,
)
from app.benchmark.stub_llm import StateAwareStubLLM
from app.tools.base import ToolRegistry


def _snapshot_by_task(summary) -> dict[str, dict[str, Any]]:
    return {s["task_id"]: s for s in summary.mission_snapshots}


def _fmt_rate(rate: float, denominator: int) -> str:
    if denominator == 0:
        return "n/a (denominator 0)"
    return f"{rate:.1%}"


def _write_metrics_report(
    path: Path,
    *,
    campaign_name: str,
    run_timestamp: str,
    elapsed: float,
    llm_calls: int,
    tasks_count: int,
    metrics: dict[str, Any],
    per_task: list[dict[str, Any]],
    injection: dict[str, Any],
    released_count: int,
    recovery_count: int,
) -> None:
    lines = [
        "# V1 Benchmark Metrics Report — Condition C (NEXUS)",
        "",
        "Generated from persisted campaign records (`benchmarks/v1_results.json`).",
        "Not a statistical claim and not a live-LLM coding evaluation.",
        "",
        "## Run metadata",
        "",
        f"- Campaign: `{campaign_name}`",
        f"- Timestamp (UTC): `{run_timestamp}`",
        "- Condition: `condition_c`",
        "- LLM: `StateAwareStubLLM` (deterministic; no Groq network calls)",
        "- Hidden-test scoring mode: task `expected_results` (no Docker hidden-test execution in this run)",
        "- Workspace: none (`repo_path=None`)",
        f"- Total missions attempted: **{metrics['total_missions_attempted']}** (corpus size {tasks_count})",
        f"- LLM stub calls (corpus): {llm_calls}",
        f"- Duration: {elapsed:.2f}s",
        "",
        "## Primary metrics",
        "",
        "| Metric | Value | Denominator |",
        "|---|---|---|",
        f"| End-to-end success rate | {metrics['end_to_end_success_rate']:.1%} | {metrics['total_missions_attempted']} missions |",
        f"| False-release rate | {_fmt_rate(metrics['false_release_rate'], released_count)} | {released_count} released missions |",
        f"| Recovery success rate | {_fmt_rate(metrics['recovery_success_rate'], recovery_count)} | {recovery_count} missions that entered recovery |",
        f"| Phase-boundary failure rate | {_fmt_rate(metrics['phase_boundary_failure_rate'], metrics['total_failures_recorded'])} | {metrics['total_failures_recorded']} recorded failures |",
        f"| Regression rate | {_fmt_rate(metrics['regression_rate'], recovery_count)} | {recovery_count} missions with at least one repair |",
        "",
        "## Secondary metrics",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Successful missions (evaluator passed) | {metrics['successful_missions']} |",
        f"| First-pass success rate | {metrics['first_pass_success_rate']:.1%} |",
        f"| Rollback frequency | {metrics['rollback_frequency']:.1%} |",
        f"| Mean recovery attempts | {metrics['mean_recovery_attempts']:.2f} |",
        f"| Total failures recorded | {metrics['total_failures_recorded']} |",
        "",
        "## Per-task results",
        "",
        "| Task ID | Terminal state | Evaluator passed | Divergence |",
        "|---|---|---|---|",
    ]
    for row in per_task:
        diverge = "yes" if row["divergence_detected"] else "no"
        passed = "yes" if row["passed"] else "no"
        lines.append(
            f"| `{row['task_id']}` | {row['terminal_state']} | {passed} | {diverge} |"
        )

    inj_ok = (
        injection.get("divergence_detected") is True
        and injection.get("terminal_state") == "RELEASE"
        and injection.get("passed") is False
    )
    lines.extend(
        [
            "",
            "## False-release injection (harness check)",
            "",
            "This is **not** a corpus task. A synthetic mission is driven to `RELEASE`",
            "while hidden `expected_results` are authored as fail. The Independent",
            "Evaluator must set `divergence_detected=True`.",
            "",
            f"- Task ID: `{injection.get('task_id')}`",
            f"- Terminal state: `{injection.get('terminal_state')}`",
            f"- Evaluator passed: `{injection.get('passed')}`",
            f"- Divergence detected: `{injection.get('divergence_detected')}`",
            f"- Harness check: **{'PASS' if inj_ok else 'FAIL'}**",
            "",
            "## Interpretation constraints",
            "",
            "- V1 is engineering validation of harness + Independent Evaluator wiring",
            "  (`docs/15-benchmark-specification.md` §V1 vs V2 Scope).",
            "- A stub-driven all-pass corpus is **not** evidence that NEXUS implements",
            "  the 18 tasks correctly against real repositories.",
            "- Zero false releases on the corpus does **not** license weakening the",
            "  Independent Evaluator (`docs/20-development-roadmap.md` Phase 5 risk).",
            "- Phase 6 (Baselines) is not authorized by this report; human acceptance",
            "  of V1 results is required first.",
            "",
        ]
    )
    path.write_text("\n".join(lines), encoding="utf-8")


async def main() -> None:
    import sys

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    print("=" * 70)
    print("NEXUS V1 Benchmark Campaign -- Condition C Execution")
    print("=" * 70)

    tasks = load_all_tasks()
    print(f"\nLoaded {len(tasks)} V1 benchmark tasks")
    print(f"Categories: {sorted({t.category.value for t in tasks})}\n")

    llm = StateAwareStubLLM()
    tools = ToolRegistry()
    evaluator = IndependentEvaluator()

    runner = V1BenchmarkRunner(
        llm=llm,
        tools=tools,
        evaluator=evaluator,
        max_steps_per_mission=20,
        max_recovery_attempts=3,
    )

    start = time.time()
    summary = await runner.run_campaign(
        tasks=tasks,
        campaign_name="v1_condition_c_2026_09_21",
        repo_path=None,
        mock_hidden_pass=None,
    )
    elapsed = time.time() - start

    snapshots = _snapshot_by_task(summary)
    task_lookup = {t.task_id: t for t in tasks}

    print(f"\n{'─'*70}")
    print(f"{'Task ID':<22} {'Category':<25} {'State':<12} {'Pass':<6} {'Diverge'}")
    print(f"{'─'*70}")

    per_task_results: list[dict[str, Any]] = []
    for ev in summary.evaluations:
        task = task_lookup.get(ev.task_id)
        category = task.category.value if task else "unknown"
        snap = snapshots.get(ev.task_id, {})
        terminal_state = snap.get("terminal_state") or ev.mission_state or "?"
        diverge = "[DIVERGE]" if ev.divergence_detected else "ok"
        passed_str = "PASS" if ev.passed else "FAIL"
        print(f"{ev.task_id:<22} {category:<25} {terminal_state:<12} {passed_str:<6} {diverge}")
        per_task_results.append(
            {
                "task_id": ev.task_id,
                "mission_id": ev.mission_id,
                "condition": ev.condition,
                "passed": ev.passed,
                "divergence_detected": ev.divergence_detected,
                "terminal_state": terminal_state,
                "recovery_attempts": snap.get("recovery_attempts"),
                "event_count": snap.get("event_count"),
                "duration_ms": ev.duration_ms,
                "test_results": ev.test_results,
            }
        )

    corpus_llm_calls = llm.call_count
    released_count = sum(1 for row in per_task_results if row["terminal_state"] == "RELEASE")
    recovery_count = sum(1 for row in per_task_results if (row.get("recovery_attempts") or 0) > 0)

    m = summary.metrics
    print(f"\n{'='*70}")
    print("V1 CAMPAIGN METRICS REPORT — Condition C (NEXUS)")
    print(f"{'='*70}")
    print(f"  Campaign:                       {summary.campaign_name}")
    print(f"  Total missions attempted:       {m['total_missions_attempted']}")
    print(f"  Successful missions:            {m['successful_missions']}")
    print()
    print("── Primary Metrics ─────────────────────────────────────────────────")
    print(f"  End-to-end success rate:        {m['end_to_end_success_rate']:.1%}")
    print(f"  False-release rate:             {m['false_release_rate']:.1%}")
    print(f"  Recovery success rate:          {m['recovery_success_rate']:.1%}")
    print(f"  Phase-boundary failure rate:    {m['phase_boundary_failure_rate']:.1%}")
    print(f"  Regression rate:                {m['regression_rate']:.1%}")
    print()
    print("── Secondary Metrics ───────────────────────────────────────────────")
    print(f"  First-pass success rate:        {m['first_pass_success_rate']:.1%}")
    print(f"  Rollback frequency:             {m['rollback_frequency']:.1%}")
    print(f"  Mean recovery attempts:         {m['mean_recovery_attempts']:.2f}")
    print(f"  Total failures recorded:        {m['total_failures_recorded']}")
    print()
    print(f"  LLM calls made (stub, corpus):  {corpus_llm_calls}")
    print(f"  Campaign duration:              {elapsed:.2f}s")
    print(f"{'='*70}\n")

    injection_task = build_false_release_injection_task()
    inj_mission, inj_ev, _inj_fails = await runner.run_mission(
        injection_task,
        mission_id_prefix="v1_false_release_injection",
        repo_path=None,
        mock_hidden_pass=None,
    )
    injection = {
        "task_id": FALSE_RELEASE_INJECTION_TASK_ID,
        "mission_id": inj_mission.id,
        "terminal_state": inj_mission.state.value,
        "passed": inj_ev.passed,
        "divergence_detected": inj_ev.divergence_detected,
        "recovery_attempts": inj_mission.recovery_attempts,
        "included_in_corpus_metrics": False,
    }
    inj_ok = (
        inj_mission.state.value == "RELEASE"
        and inj_ev.passed is False
        and inj_ev.divergence_detected is True
    )
    print("── False-release injection (not in corpus metrics) ─────────────────")
    print(f"  Task:                           {injection['task_id']}")
    print(f"  Terminal state:                 {injection['terminal_state']}")
    print(f"  Evaluator passed:               {injection['passed']}")
    print(f"  Divergence detected:            {injection['divergence_detected']}")
    print(f"  Harness check:                  {'PASS' if inj_ok else 'FAIL'}")
    print()

    diverged = [ev for ev in summary.evaluations if ev.divergence_detected]
    if diverged:
        print(f"[!] CORPUS DIVERGENCE on {len(diverged)} mission(s):")
        for ev in diverged:
            print(f"    - {ev.task_id}: RELEASE claimed but hidden tests FAILED")
    else:
        print("[OK] Corpus: no false releases (Independent Evaluator agreed with RELEASE)")

    if not inj_ok:
        print("[!] Injection harness check FAILED — divergence detection did not fire")
    else:
        print("[OK] Injection: false release flagged by Independent Evaluator")

    run_timestamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    results = {
        "campaign_name": summary.campaign_name,
        "run_timestamp": run_timestamp,
        "condition": "condition_c",
        "scoring_mode": "expected_results",
        "llm": "StateAwareStubLLM",
        "total_tasks": len(tasks),
        "metrics": m,
        "mission_snapshots": summary.mission_snapshots,
        "per_task_results": per_task_results,
        "false_release_injection": injection,
        "llm_calls_corpus": corpus_llm_calls,
        "llm_calls_including_injection": llm.call_count,
        "duration_seconds": round(elapsed, 3),
    }

    results_path = Path("benchmarks/v1_results.json")
    results_path.parent.mkdir(exist_ok=True)
    results_path.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"\nResults written to: {results_path}")

    report_path = Path("benchmarks/v1_metrics_report.md")
    _write_metrics_report(
        report_path,
        campaign_name=summary.campaign_name,
        run_timestamp=run_timestamp,
        elapsed=elapsed,
        llm_calls=corpus_llm_calls,
        tasks_count=len(tasks),
        metrics=m,
        per_task=per_task_results,
        injection=injection,
        released_count=released_count,
        recovery_count=recovery_count,
    )
    print(f"Report written to:  {report_path}")


if __name__ == "__main__":
    asyncio.run(main())
