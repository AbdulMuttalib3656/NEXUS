# 06 — UI/UX Specification

The dashboard exists to demonstrate the engineering system, not to be the main project. Backend/orchestration correctness takes priority over visual complexity (product requirement priority #5).

## 1. Dashboard

Landing view: list of missions with status badges (running / released / rolled back / failed / cancelled), start time, current state, and mission type (existing-repo / from-scratch).

## 2. Mission Creation

Form: mission title, mode (existing-repo vs from-scratch), repository URL/path (if existing-repo) or spec text (if from-scratch), acceptance criteria (structured list), optional configuration overrides.

## 3. Mission Status

Detail view for a single mission: current state, state history breadcrumb, elapsed time, agent currently active.

## 4. Lifecycle Visualization

A rendering of the state machine (mirroring `13-state-machine-specification.md`'s diagram) with the current state highlighted and visited states marked.

## 5. Agent Activity

Chronological feed of agent invocations: which agent, what phase, summarized input/output, tool calls issued.

## 6. Tool Execution

Expandable log of each tool call: tool name, arguments (secrets redacted), result, duration.

## 7. Git Changes

Diff viewer for commits made during the mission; links to underlying Git objects.

## 8. Test Results

Structured pass/fail table per test run, with stdout/stderr available on expand.

## 9. Deployment Status

Status of the DEPLOY/OBSERVE phase: container health, simulated deployment result.

## 10. Failure Information

Failure record detail: classification (implementation/test/deployment), evidence, timestamp, originating state.

## 11. Recovery Timeline

Visual timeline of DIAGNOSE → REPAIR → VERIFY cycles for a given failure, including retry count vs configured maximum.

## 12. Verification

Verifier's independent-of-the-Debugger pass/fail judgment and the evidence it used, shown separately from the Tester's earlier result (they are deliberately distinct evidence sources). Labeled explicitly as "NEXUS's own verification" to avoid a viewer conflating it with independent benchmark certification (see §12a below).

## 12a. Independent Evaluation (audit addition)

For any mission with a `benchmark_task_id`, a distinct panel shows the Independent Evaluator's result (`benchmark_evaluations.passed`, hidden-test-level pass/fail detail — never the hidden test content itself) alongside, but visually and structurally separate from, the Verification panel (§12) and the Release/Rollback panel (§13). When `missions.status == "released"` but `benchmark_evaluations.passed == false`, the UI surfaces this divergence prominently (e.g. a warning-styled "false release" badge) rather than only showing the mission's own self-reported success — this is the dashboard's primary means of making the false-release-rate metric (`17-evaluation-metrics.md` #1a) legible to a human reviewer, not just a number in an aggregate table.

## 13. Release/Rollback

Final mission outcome screen: RELEASE summary or ROLLBACK/FAILED explanation, with a link to the full trajectory and, where applicable, a link to the mission's Independent Evaluation panel (§12a) — the release screen must not imply a benchmark mission's story ends at RELEASE when evaluator scoring is still pending or has diverged.

## 14. Benchmark Dashboard

List of benchmark suites and runs, with per-condition aggregate status — for a V1 run, this is a single (NEXUS/Condition C) column, not an empty or placeholder A/B/C comparison table (see `15-benchmark-specification.md` §V1 vs V2 Scope); V2 runs show the full three-condition comparison. Each run's aggregate includes the false-release rate alongside the primary success rate, both computed from `benchmark_evaluations`, never from `missions.status` alone.

## 15. Experiment Results

Table/chart view of metrics (`17-evaluation-metrics.md`) per condition, with the caveat clearly shown that results are only populated after benchmarks actually run — no placeholder "example" numbers in the shipped UI. A V1-only dataset renders as a single-condition table, explicitly labeled "engineering validation, not a comparative result" — it must not render as an empty three-column A/B/C table implying comparison data is simply "not yet loaded."

## 16. Metrics Visualization

Charts for success rate, recovery rate, phase-boundary failure rate, execution time, and token usage, per condition. Simple bar/line charts are sufficient — no dedicated analytics platform (non-goal).

## 17. Error States

Every view has an explicit error state (API unreachable, mission not found, malformed data) rather than a blank screen.

## 18. Loading States

Skeleton/spinner states for mission list, mission detail, and metrics views while data loads.

## 19. Design Notes

- Framework: React frontend (see `04-software-architecture.md`), calling the FastAPI backend.
- Visual polish should be genuine but proportionate — this is an engineering dashboard, not a marketing site. See `frontend-design` guidance at implementation time for concrete styling choices.
- ASSUMPTION: no multi-user auth/roles needed for the dashboard in V1 (matches API assumption in `07-api-specification.md`).
