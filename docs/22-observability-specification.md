# 22 — Observability Specification

Cross-references: `11-data-model.md` (`events` table), `17-evaluation-metrics.md`, `25-reproducibility-plan.md`.

## 1. Structured Logging

All logs are structured JSON with, at minimum: `timestamp`, `level`, `mission_id` (if applicable), `correlation_id`, `message`, and a `component` field identifying the emitting module. Secret redaction (per `08-security-specification.md` §19) is applied at the logging layer before any log line is written or persisted.

## 2. Mission Timeline

Every mission's full timeline is reconstructable by querying `events` (and the more specific tables it corresponds to — `mission_states`, `agent_actions`, etc., see `11-data-model.md`) ordered by `created_at`. This is the concrete implementation of the product requirement "every mission should be reconstructable from its event history."

## 3. State Transitions

Each transition emits an event: `{ "event_type": "state_transition", "payload": { "from_state": ..., "to_state": ..., "evidence_ref": ... } }`.

## 4. Agent Actions

Each agent invocation emits an event referencing its `agent_actions` row, including a digest of input/output (full detail available via the referenced row, not duplicated into the event payload to avoid bloat).

## 5. Tool Calls

Each tool call emits an event referencing its `tool_calls` row (arguments redacted per `08-security-specification.md`).

## 6. Test Results

Each test run emits an event referencing its `test_results` row.

## 7. Failures

Each failure emits an event referencing its `failures` row, including classification.

## 8. Repairs

Each repair attempt emits an event referencing its `repairs` row, including `attempt_number`.

## 9. Verification

Each verification emits an event referencing its `verifications` row.

## 9a. Independent Evaluation (audit addition)

For any mission with a `benchmark_task_id`, the Independent Evaluator's run emits an event referencing its `benchmark_evaluations` row (`11-data-model.md`), including per-hidden-test pass/fail detail but never the hidden test implementation itself (the event payload is subject to the same access controls as the underlying table — see `08-security-specification.md` §22). This event is emitted after `RELEASE`/`ROLLBACK`/`FAILED` (the mission's own terminal event), never before, since Independent Evaluation is asynchronous to and does not gate the mission's own lifecycle (`13-state-machine-specification.md` RELEASE §Scope note).

## 10. Deployment Events

DEPLOY/OBSERVE phase activity emits events referencing `deployments` rows and any health-check results.

## 11. Rollbacks

A rollback emits an event referencing the `git_operations` row for the restoration, plus the reason (recovery-budget exhausted, repeated-hypothesis escalation, etc. — per `18-failure-recovery-specification.md`).

## 12. Metrics

Metrics themselves are not separately logged as events — they are computed on demand by the Evaluation layer from the above event/table data (see `17-evaluation-metrics.md`), keeping the event log as the single source of truth rather than having two divergent representations.

## Correlation IDs / Mission IDs

Every event, log line, agent action, and tool call carries `mission_id`. A separate `correlation_id` is generated per logical "cycle" within a mission (e.g. one DIAGNOSE→REPAIR→VERIFY cycle shares a correlation ID distinct from the next cycle's), enabling filtering to a single recovery attempt's full activity without manually correlating timestamps.

## Design for HORIZON

The `events` table and the per-table evidence records are deliberately structured (rather than free-text logs) so a downstream project (HORIZON, studying prediction of impending agent failure) could consume NEXUS's trajectory data without needing NEXUS-specific parsing beyond the schema in `11-data-model.md`. NEXUS does not implement HORIZON itself — this is a design consideration only, ensuring the data NEXUS produces is high-quality and structured enough to be useful later.
