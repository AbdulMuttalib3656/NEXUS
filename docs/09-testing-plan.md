# 09 — Testing Plan

Cross-references: `04-software-architecture.md` §20, `08-security-specification.md`.

## 1. Unit Testing

Pure logic, all I/O mocked: state transition rules, metric formulas, schema validators, tool argument validation, prompt template rendering.

## 2. Integration Testing

Real test PostgreSQL instance, mocked LLM provider (deterministic canned responses), real tool execution against a disposable scratch Git repo.

## 3. System Testing

Full mission run end-to-end: real (or recorded/replayed) LLM calls, real Docker execution, real Git operations against a throwaway repository fixture.

## 4. Agent Testing

Each agent tested against its formal contract (`12-agent-contracts.md`): given a fixed context, does it request only allowed tools, and does its output validate against its schema.

## 5. State-Machine Testing

Every defined transition (`13-state-machine-specification.md`) tested for: valid entry conditions accepted, invalid transitions rejected, retry/timeout rules enforced.

## 6. API Testing

Contract tests for every endpoint in `07-api-specification.md`: request/response schema conformance, auth enforcement, error status codes.

## 7. Docker Execution Testing

Container resource limits enforced, timeout enforced, cleanup happens even on failure, network isolation behaves as configured.

## 8. Git Testing

Checkpoint creation, rollback restoration, diff capture, and refusal of destructive operations (force-push, history rewrite) outside explicit authorization.

## 9. Failure Injection Testing

Deliberately inject: implementation failure, test failure, deployment failure — confirm NEXUS classifies and routes each to the correct recovery path.

## 10. Recovery Testing

DIAGNOSE → REPAIR → VERIFY cycle tested for: successful repair, failed repair within retry budget, failed repair exceeding retry budget (→ ROLLBACK/FAILED).

## 11. Regression Testing

A repair must not be accepted if it breaks a previously passing test — Verifier evidence includes the full test suite result, not just the originally failing test.

## 12. Security Testing

- Attempted path traversal via filesystem tool → rejected
- Attempted tool call outside an agent's contract → rejected and logged
- Attempted command outside the shell allowlist → rejected
- Secret redaction verified in logs and persisted records

## 13. Benchmark Testing

Benchmark task loader validates every task file against its schema (`15-benchmark-specification.md`) before a run starts; a malformed task fails fast rather than corrupting a run's results.

**Benchmark / Independent Evaluation Testing (audit addition):** distinct from general benchmark loader testing above, this category specifically verifies the agent-authored-vs-hidden-test separation that the Independent Evaluator depends on (`15-benchmark-specification.md` §Independent Evaluation, `08-security-specification.md` §22):
- Assert that no code path used for agent context assembly (Planner/Coder/Tester/Debugger/Verifier, and Condition A/B equivalents) can retrieve `benchmark_tasks.hidden_acceptance_tests` — a repository-layer unit test asserting `get_for_agent()` never selects that column, plus an integration test that inspects actual assembled agent prompts across a full mission run for hidden-test content leakage.
- Assert the Independent Evaluator runs in a container distinct from any agent-invoked container (no container ID reuse).
- Assert `benchmark_evaluations.passed` can diverge from `missions.status == "released"` (a deliberately-constructed test task where the agent-visible tests pass but a hidden test fails) — confirming the false-release-rate metric (`17-evaluation-metrics.md` #1a) is actually measurable, not just defined on paper.
- Assert the benchmark evaluation API endpoint (`07-api-specification.md` §13) never returns hidden test implementation content, only pass/fail results.

## 14. Reproducibility Testing

Given the same recorded LLM responses, config, and repository state, a mission run produces the same sequence of state transitions (deterministic where the spec requires determinism — see `13-state-machine-specification.md`).

## Test Categories Checklist

| Category | Covered by |
|---|---|
| Normal execution | System tests |
| Invalid state transitions | State-machine tests |
| Tool failure | Integration + security tests |
| Test failure | Failure injection tests |
| Deployment failure | Failure injection tests |
| Repair failure | Recovery tests |
| Repeated failure | Recovery tests (retry budget) |
| Rollback | Git tests + recovery tests |
| Corrupted state | State-machine tests |
| Timeout | Docker execution tests |
| API failure | Agent tests (LLM failure path) |
| LLM failure | Agent tests |

## Coverage Targets

No specific coverage percentage is claimed here — this document defines what must be tested, not a fabricated number. A coverage target (e.g. line coverage threshold for `app/state_machine` and `app/tools`, the highest-risk modules) should be set once the codebase exists and measured, not assumed in advance (OPEN QUESTION).
