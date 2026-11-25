# 18 — Failure and Recovery Specification

Cross-references: `13-state-machine-specification.md`, `12-agent-contracts.md` (Debugger), `17-evaluation-metrics.md`.

## 1. Failure Detection

Failures are detected only from deterministic evidence where one exists (test exit codes, container exit codes, HTTP health-check status), never from an agent's unverified self-report. Detection points: TEST, DEPLOY, OBSERVE, REPAIR, VERIFY (see state machine transitions).

## 2. Failure Classification

V1 failure categories:
- `implementation` — the Coder's patch itself is broken (surfaces at TEST typically, but may surface later).
- `test` — a test fails (may indicate an implementation bug or a bad test).
- `deployment` — the build/startup step fails (DEPLOY state).

Classification is assigned by the detecting state's evidence type by default, and refined by the Debugger's diagnosis (the initial classification may be revised once root cause is known — e.g. a "deployment" failure whose root cause is actually an implementation bug from an earlier phase is exactly the "phase-boundary failure" the research question targets, see `17-evaluation-metrics.md` metric #3).

## 3. Evidence Collection

Every failure's `evidence` field (`11-data-model.md`) captures: the triggering tool call's raw output, the originating state, timestamp, and (once diagnosed) the Debugger's stated root-cause hypothesis and confidence.

## 4. Root-Cause Hypothesis

Produced by the Debugger in DIAGNOSE (see `12-agent-contracts.md`). Includes a confidence level (`low|medium|high`) and the specific evidence used, so a low-confidence hypothesis can be distinguished from a well-evidenced one in later analysis.

## 5. Repair Generation

Produced by the Debugger in REPAIR: a patch targeting the hypothesized root cause, committed via the `git` tool.

## 6. Repair Validation

The repair's originating test is re-run immediately after the repair commit (within REPAIR, before transitioning to VERIFY) as a fast local check — this is distinct from and does not replace the Verifier's independent full-suite re-run.

## 7. Regression Testing

The Verifier always re-runs the **full** test suite, not just the originally failing test, so a repair that fixes the target failure but breaks something else is caught (see `17-evaluation-metrics.md` regression rate).

## 8. Verification

Handled by the Verifier agent (`12-agent-contracts.md`), independent *of the Debugger* — the same agent that wrote a repair never certifies its own correctness. This role-level independence (Verifier ≠ Debugger) is necessary but not sufficient for benchmark purposes: the Verifier is still a NEXUS-internal agent, and for missions run under a benchmark task, final scoring is additionally certified by the Independent Evaluator against hidden acceptance tests the Verifier never sees (`15-benchmark-specification.md` §Independent Evaluation, `12-agent-contracts.md` Verifier §"Important scope correction"). This distinction matters specifically in a recovery context: a repair could pass the Verifier's re-run of agent-visible tests while still failing a hidden acceptance test that captures a requirement no agent-authored test happened to cover — that divergence is itself informative (see `17-evaluation-metrics.md` metric #1a, false-release rate) and is exactly the scenario a purely self-referential recovery loop would never surface.

## 9. Retry

**Recovery-attempt budget:** a mission-level counter, incremented each time the mission enters DIAGNOSE for a given originating failure chain. DECISION REQUIRED — default proposed: **max 3 recovery attempts** per mission before forced ROLLBACK/FAILED. This is distinct from the LLM-call-level retry policy in `05-ai-specification.md` §9, which handles transient provider errors and does not count against this budget.

## 10. Rollback

Triggered when the recovery-attempt budget is exhausted at DIAGNOSE, REPAIR, or VERIFY. Restores the pre-mission Git checkpoint (see `23-git-workflow.md`). Rollback itself is deterministic controller logic, not agent-decided.

## 11. Terminal Failure

`FAILED` is reached when: PLAN cannot produce a plan, IMPLEMENT cannot produce a valid patch, DIAGNOSE cannot produce a hypothesis (evidence not reproducible), or ROLLBACK's own restoration fails. `FAILED` always preserves the terminal evidence for later inspection.

## Maximum Recovery Attempts

3 (DECISION REQUIRED default, see §9). Configurable per mission via `config_overrides` (see `21-configuration-specification.md`), but the default must be conservative enough to prevent runaway LLM cost during benchmark runs.

## Preventing Infinite Recovery Loops

- The recovery-attempt counter is incremented deterministically by the controller on every DIAGNOSE entry — an agent cannot reset or influence this counter.
- If the Debugger produces the same root-cause hypothesis twice in a row (a simple string/semantic-similarity check — DECISION REQUIRED on exact method, proposed: exact-match on a normalized hypothesis string for V1, given simplicity), the mission escalates directly to ROLLBACK regardless of remaining budget, since repeating the same diagnosis is strong evidence recovery is stuck.

## When NEXUS Must Stop and Report Failure

- Recovery-attempt budget exhausted → ROLLBACK (or FAILED if rollback itself fails).
- No reproducible evidence for diagnosis → FAILED immediately (no point spending a recovery attempt on an ungrounded guess).
- Any state's configured timeout is exceeded → the state's failure path is taken (routes to DIAGNOSE if applicable, or FAILED for PLAN/IMPLEMENT timeouts, which have no DIAGNOSE path since no committed artifact exists yet to diagnose).
