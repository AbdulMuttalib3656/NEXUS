# 17 — Evaluation Metrics

Cross-references: `16-experiment-design.md`, `11-data-model.md`, `22-observability-specification.md`. All metrics are computed by the Evaluation layer purely from persisted events — never from live agent state — so they are always reproducible after the fact.

## Primary Metrics

### 1. End-to-end success rate
`successful_missions / total_missions`, where a mission is "successful" if `benchmark_evaluations.passed == true` — the Independent Evaluator's hidden-acceptance-test result — for benchmark-context missions. Computed per condition, per complexity level, and overall.

**Audit correction:** an earlier revision of this formula defined success as `missions.status == "released"` **and** `verifications.passed == true` — both of which are evidence produced by NEXUS's own agents (or, in a baseline condition, by that condition's own self-evaluation), not by an independent authority. This is exactly the self-evaluation leakage the Independent Evaluator (`15-benchmark-specification.md` §Independent Evaluation) exists to prevent, and using agent-internal evidence as the primary research metric would have undermined the experiment's validity. `missions.status` and `verifications.passed` remain useful secondary/diagnostic signals (e.g. for computing the false-release rate below) but are no longer the primary success criterion. For non-benchmark, ad hoc missions (no `benchmark_task_id`, no hidden tests available), `missions.status == "released"` **and** `verifications.passed == true` remains the only available signal, and this limitation is disclosed rather than silently treated as equivalent to an independently-scored result.

### 1a. False-release rate (new metric, audit addition)
`missions_released_but_failed_evaluator / missions_released`, where a mission is counted if `missions.status == "released"` but `benchmark_evaluations.passed == false`. This directly measures how often NEXUS's (or a baseline condition's) own evidence-gating incorrectly certifies success — the quantity TeamBench (Kim et al., 2026) found to be substantial (49% of failing submissions approved) under self/prompt-only evaluation in a comparable setting (see `19-research-and-novelty.md`). A NEXUS-vs-baseline comparison on this metric specifically tests whether evidence-gated transitions (vs self-report) reduce false releases — directly relevant to the primary hypothesis.

### 2. Recovery success rate
`missions_recovered / missions_that_entered_recovery`, where "entered recovery" means the mission reached `DIAGNOSE` at least once, and "recovered" means it subsequently reached `RELEASE`.

### 3. Phase-boundary failure rate
`failures_where_originating_state != detecting_state / total_failures`. A failure "crosses a phase boundary" when the root cause (per the Debugger's `root_cause_hypothesis` and the implicated code/state) originates in an earlier phase than the one in which it was detected — e.g. an IMPLEMENT-phase bug only caught at OBSERVE. This is the metric most directly tied to the research hypothesis.

### 4. Regression rate
`missions_where_a_previously_passing_test_fails_after_repair / missions_with_at_least_one_repair`. Computed by comparing `test_results` before and after each `repairs` row's associated re-run.

## Secondary Metrics

- **First-pass success:** mission reaches `RELEASE` without ever entering `DIAGNOSE`. `first_pass_successes / total_missions`.
- **Rollback frequency:** `missions_with_status_rolled_back / total_missions`.
- **Human intervention:** count of missions requiring a `CANCELLED` status or manual config override mid-run (V1 has minimal human-in-the-loop by design, so this is expected to be near zero — deviations are notable).
- **Repair attempts:** mean and distribution of `repairs.attempt_number` max per mission.
- **Tool calls:** count of `tool_calls` rows per mission, per condition.
- **Execution time:** `missions.updated_at - missions.created_at` for terminal missions; also per-state duration from `mission_states.entered_at`/`exited_at`.
- **LLM calls:** count of `agent_actions` rows per mission (a proxy — each action corresponds to at least one LLM call, more if retries occurred; retry counts are tracked separately in the action's stored metadata).
- **Token usage:** sum of `usage` fields from LLM responses, aggregated per mission and per condition (requires the LLM abstraction layer to surface `TokenUsage` into persisted evidence, per `05-ai-specification.md` §2).
- **Estimated cost:** `token_usage * provider_rate`, where `provider_rate` is a configuration value updated to match current provider pricing at analysis time — never hardcoded as a permanent assumption, since provider pricing changes.
- **Failed transitions:** count of rejected/invalid transition attempts (per `13-state-machine-specification.md` "Invalid Transitions").
- **Unnecessary transitions:** DIAGNOSE→REPAIR→VERIFY cycles that end in the same failure recurring (a proxy for wasted recovery effort) — `repairs` rows with `outcome == "failed"`.
- **Verification failures:** count of `verifications.passed == false` rows per mission.

## Formula-to-Event Mapping

All formulas above reference only the tables defined in `11-data-model.md`. No metric requires data outside that schema; if a future metric needs new data, the schema must be extended first (schema and metrics must never silently diverge, per the cross-document consistency rule in the master architecture).

## Aggregation Methodology

- Per-mission metrics roll up to per-condition (A/B/C) and per-complexity-level aggregates using simple arithmetic mean/rate, not a weighted scheme, unless a specific analysis calls for weighting (documented explicitly if so).
- Aggregates are computed separately for V1 and V2 datasets — V1's small sample is explicitly labeled as engineering validation, not a statistical claim (see `16-experiment-design.md` §Repetitions). **V1 aggregates are single-condition (NEXUS/C only)** — per-condition comparison tables and any A-vs-B-vs-C aggregate only apply from V2 onward, per `15-benchmark-specification.md` §V1 vs V2 Scope. A V1 report showing only a "Condition C" column (with no A/B columns to compare against) is correct, not incomplete.

## Handling of Missing/Failed Runs

- A mission that ends in `FAILED` or `ROLLBACK` counts as a non-success in the end-to-end success rate — it is **never** excluded from the denominator.
- A mission that errors out due to infrastructure failure unrelated to the condition under test (e.g. LLM provider outage, not a mission-logic failure) is flagged in `events` as an `infrastructure_error` and reported separately, with the numerator/denominator shown both including and excluding such runs — but never silently dropped without disclosure (research requirement RR3: no selective removal of failed runs).
- Every metrics report must state `total_missions_attempted` alongside any rate, so a reader can always see the denominator.
