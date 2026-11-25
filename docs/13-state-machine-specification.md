# 13 — State Machine Specification

This is one of the most important documents in the NEXUS specification. Cross-references: `12-agent-contracts.md`, `18-failure-recovery-specification.md`, `11-data-model.md` (`mission_states` table), `08-security-specification.md`.

## Complete State Diagram

```mermaid
stateDiagram-v2
    [*] --> PLAN
    PLAN --> IMPLEMENT: plan approved (evidence: valid plan_steps)
    PLAN --> FAILED: unplannable
    PLAN --> CANCELLED: user cancel

    IMPLEMENT --> TEST: patch committed (evidence: git commit + diff)
    IMPLEMENT --> FAILED: coder unable to produce valid patch after retries
    IMPLEMENT --> CANCELLED: user cancel

    TEST --> DEPLOY: all tests pass (evidence: test_results, failed_count=0)
    TEST --> DIAGNOSE: test failure (evidence: test_results, failed_count>0)
    TEST --> CANCELLED: user cancel

    DEPLOY --> OBSERVE: deployment simulation started (evidence: deployment record)
    DEPLOY --> DIAGNOSE: deployment failure
    DEPLOY --> CANCELLED: user cancel

    OBSERVE --> VERIFY: stable observation window elapsed, no new failures
    OBSERVE --> DIAGNOSE: observed failure
    OBSERVE --> CANCELLED: user cancel

    DIAGNOSE --> REPAIR: root-cause hypothesis produced
    DIAGNOSE --> ROLLBACK: retry budget exhausted at diagnose stage
    DIAGNOSE --> FAILED: diagnosis impossible (no reproducible evidence)

    REPAIR --> VERIFY: patch committed, originating test re-run passes locally
    REPAIR --> DIAGNOSE: patch invalid or originating test still fails, retry budget remains
    REPAIR --> ROLLBACK: retry budget exhausted

    VERIFY --> RELEASE: verifier passed=true
    VERIFY --> DIAGNOSE: verifier passed=false, retry budget remains
    VERIFY --> ROLLBACK: verifier passed=false, retry budget exhausted

    RELEASE --> [*]
    ROLLBACK --> [*]
    FAILED --> [*]
    CANCELLED --> [*]
```

## State Definitions

### PLAN
- **Entry conditions:** mission created, no prior state.
- **Responsible agent:** Planner.
- **Allowed actions:** read-only repo/spec inspection, plan production.
- **Required evidence:** `plan_steps` mapped to every item in `acceptance_criteria`.
- **Success condition:** all acceptance criteria have at least one mapped plan step.
- **Failure condition:** Planner cannot produce a complete mapping after retries.
- **Valid next states:** `IMPLEMENT`, `FAILED`, `CANCELLED`.
- **Retry rules:** LLM-level retries only (`05-ai-specification.md` §9); no separate PLAN-level retry loop in V1.
- **Timeout:** configurable, default DECISION REQUIRED (proposed: 5 minutes wall-clock for planning phase).
- **Persistence:** `mission_states` row on entry; `agent_actions` row per Planner invocation.

### IMPLEMENT
- **Entry conditions:** valid plan from PLAN.
- **Responsible agent:** Coder.
- **Allowed actions:** filesystem read/write, git commit (no push/force-push).
- **Required evidence:** at least one Git commit with a non-empty diff.
- **Success condition:** commit produced; files touched are a superset consistent with plan steps.
- **Failure condition:** no valid commit after retries.
- **Valid next states:** `TEST`, `FAILED`, `CANCELLED`.
- **Retry rules:** LLM-level retries; a malformed/rejected tool call does not itself count as a mission-level retry (see `18-failure-recovery-specification.md` for the distinction between agent-call retries and mission-level recovery attempts).
- **Timeout:** DECISION REQUIRED (proposed: 10 minutes wall-clock).
- **Persistence:** `git_operations` row for the commit; `agent_actions` row for the Coder invocation.

### TEST
- **Entry conditions:** committed implementation from IMPLEMENT.
- **Responsible agent:** Tester.
- **Allowed actions:** write test files, execute pytest via Docker.
- **Required evidence:** `test_results` row with `passed_count`/`failed_count` from an actual exit code, not agent self-report.
- **Success condition:** `failed_count == 0`.
- **Failure condition:** `failed_count > 0`.
- **Valid next states:** `DEPLOY` (success), `DIAGNOSE` (failure), `CANCELLED`.
- **Retry rules:** none at this state level — a test failure is not retried in place, it transitions to DIAGNOSE (the recovery lifecycle owns retries).
- **Timeout:** bounded by Docker execution timeout (`24-docker-execution-specification.md`).
- **Persistence:** `test_results` row; `tool_calls` row for the pytest invocation.

### DEPLOY
- **Entry conditions:** tests passed.
- **Responsible agent:** none directly (controller-driven deployment simulation) — DECISION REQUIRED: V1 "deployment" is a simulated/local step (e.g. build + smoke-run in Docker), not a real cloud deploy, per hardware/scope constraints.
- **Allowed actions:** Docker build/run of the target application.
- **Required evidence:** `deployments` row with status.
- **Success condition:** simulated deployment starts without error.
- **Failure condition:** build or startup failure.
- **Valid next states:** `OBSERVE` (success), `DIAGNOSE` (failure), `CANCELLED`.
- **Retry rules:** none in place; failure routes to DIAGNOSE.
- **Timeout:** DECISION REQUIRED (proposed: 5 minutes).
- **Persistence:** `deployments` row.

### OBSERVE
- **Entry conditions:** deployment started.
- **Responsible agent:** none directly — controller polls health/log evidence for a bounded observation window.
- **Allowed actions:** read-only log/health inspection.
- **Required evidence:** no new failure signals during the observation window.
- **Success condition:** window elapses cleanly.
- **Failure condition:** a failure signal appears during the window.
- **Valid next states:** `VERIFY` (success), `DIAGNOSE` (failure), `CANCELLED`.
- **Retry rules:** none; observation is a fixed window, not retried.
- **Timeout:** the observation window itself IS the timeout — DECISION REQUIRED (proposed: 60 seconds for V1 simulated deployments).
- **Persistence:** `events` rows for health checks performed.

### DIAGNOSE
- **Entry conditions:** a `Failure` record exists from TEST, DEPLOY, OBSERVE, REPAIR, or VERIFY.
- **Responsible agent:** Debugger (diagnose mode).
- **Allowed actions:** read-only inspection of failure evidence, prior repair history.
- **Required evidence:** `root_cause_hypothesis`.
- **Success condition:** a hypothesis is produced.
- **Failure condition:** no reproducible evidence / no hypothesis producible.
- **Valid next states:** `REPAIR` (success), `ROLLBACK` (retry budget exhausted), `FAILED` (diagnosis impossible).
- **Retry rules:** counts against the mission's recovery-attempt budget (`18-failure-recovery-specification.md`).
- **Timeout:** DECISION REQUIRED (proposed: 5 minutes).
- **Persistence:** `agent_actions` row; hypothesis stored in `failures.evidence` or a linked record.

### REPAIR
- **Entry conditions:** a root-cause hypothesis exists.
- **Responsible agent:** Debugger (repair mode).
- **Allowed actions:** filesystem read/write, git commit, shell (re-run originating test only, via Docker).
- **Required evidence:** new commit; originating test re-run result.
- **Success condition:** originating test passes locally.
- **Failure condition:** patch invalid, or originating test still fails.
- **Valid next states:** `VERIFY` (success), `DIAGNOSE` (retry budget remains), `ROLLBACK` (retry budget exhausted).
- **Retry rules:** counts against the recovery-attempt budget; see `18-failure-recovery-specification.md` for exact max.
- **Timeout:** DECISION REQUIRED (proposed: 10 minutes).
- **Persistence:** `repairs` row per attempt; `git_operations` row for the repair commit.

### VERIFY
- **Entry conditions:** a repair claims local success, OR the mission reaches this state directly after a clean OBSERVE (first-pass success path).
- **Responsible agent:** Verifier.
- **Allowed actions:** read-only inspection, independent re-run of the agent-visible test suite via Docker.
- **Required evidence:** `verifications` row with `passed` boolean and evidence reviewed.
- **Success condition:** `passed == true`.
- **Failure condition:** `passed == false`.
- **Valid next states:** `RELEASE` (success), `DIAGNOSE` (retry budget remains), `ROLLBACK` (retry budget exhausted).
- **Retry rules:** a failed verification counts against the recovery-attempt budget.
- **Timeout:** bounded by Docker execution timeout for the full suite re-run.
- **Persistence:** `verifications` row.
- **Scope note:** `verifications.passed` gates the mission's own internal transition to `RELEASE` — it is Verifier-agent evidence, not independent certification. See `12-agent-contracts.md` Verifier §"Important scope correction."

### RELEASE
- **Entry conditions:** Verifier passed.
- **Responsible agent:** none (controller finalizes).
- **Allowed actions:** final Git tag/marker of the release commit; if the mission has a `benchmark_task_id`, trigger the Independent Evaluator (see `15-benchmark-specification.md` §Independent Evaluation) to score the mission against hidden acceptance tests. Independent-evaluator scoring happens *after* RELEASE, is asynchronous to the mission's own lifecycle, and does not block or reverse the mission's `released` status — it produces a separate `benchmark_evaluations` row (`11-data-model.md`) that may disagree with the mission's self-reported success.
- **Required evidence:** none further required for the mission's own terminal state; a `benchmark_evaluations` row is required before the *benchmark run* (not the mission) is considered complete, for benchmark-context missions.
- **Success condition:** N/A (terminal, for the mission's own lifecycle).
- **Failure condition:** N/A.
- **Valid next states:** none (terminal).
- **Retry rules:** N/A.
- **Timeout:** N/A.
- **Persistence:** `mission_states` closed; `missions.status = "released"`; `benchmark_evaluations` row created if applicable.

### ROLLBACK
- **Entry conditions:** recovery-attempt budget exhausted at DIAGNOSE, REPAIR, or VERIFY.
- **Responsible agent:** none (controller-driven, deterministic).
- **Allowed actions:** Git restoration to the pre-mission checkpoint.
- **Required evidence:** `git_operations` row confirming restoration to the checkpoint commit.
- **Success condition:** repository restored.
- **Failure condition:** restoration itself fails (escalates to `FAILED` with this as evidence — a rare, high-severity case).
- **Valid next states:** none (terminal, except the rare escalation to `FAILED`).
- **Retry rules:** N/A.
- **Timeout:** N/A.
- **Persistence:** `mission_states` closed; `missions.status = "rolled_back"`.

### FAILED
- **Entry conditions:** unplannable mission, unrecoverable implementation failure, diagnosis impossible, or rollback restoration failure.
- **Responsible agent:** none.
- **Allowed actions:** none (terminal).
- **Required evidence:** the terminal failure's originating evidence is preserved and linked.
- **Valid next states:** none.
- **Persistence:** `missions.status = "failed"`.

### CANCELLED
- **Entry conditions:** explicit user cancellation request, valid from any non-terminal state.
- **Responsible agent:** none.
- **Allowed actions:** graceful teardown of any running Docker containers.
- **Valid next states:** none.
- **Persistence:** `missions.status = "cancelled"`.

## Invalid Transitions

Any transition not explicitly listed above is invalid and rejected by the Transition Evaluator with a `409`-equivalent internal error, logged as a security/integrity event (an agent or bug attempting to force an invalid transition is itself an incident worth recording, per `08-security-specification.md`'s audit trail principle). Examples of explicitly invalid transitions: `PLAN → TEST` (skipping IMPLEMENT), `RELEASE → DIAGNOSE` (no re-entry to a terminal state), `TEST → RELEASE` (skipping DEPLOY/OBSERVE/VERIFY).

## Determinism

Transitions driven purely by deterministic evidence (test exit codes, presence of a commit, elapsed time) are fully deterministic. Transitions that depend on an LLM judgment (Planner's "is this plan complete," Verifier's "does this pass") are LLM-assisted but still evidence-gated — the LLM's structured judgment is treated as evidence, and the actual state transition logic (which next state a given judgment plus evidence maps to) is deterministic code, not LLM-decided. This distinction is the crux of the research contribution (see `19-research-and-novelty.md`).
