# Phase 8 Research Analysis

## 1. Executive Summary

This report analyzes the completed V1/V2 artifacts and designs the next discriminating experiment. It separates measured observations from interpretation and does not treat the all-pass result as evidence that NEXUS is superior.

The V2 artifact is internally consistent: 54 missions, 18 tasks under each of Conditions A, B, and C, one repetition, no duplicate task-condition-repetition records, and one evaluator record per trajectory. Each condition received 18/18 evaluator passes. No failures, recovery entries, rollbacks, phase-boundary failures, regressions, or evaluator divergences were observed.

The evidence is **insufficient to determine the research hypothesis**. The run validates the crossing and persistence harness under a deterministic provider, but it does not identify reliability or recovery effects. The next meaningful experiment requires live-LLM variability together with controlled failure injection and actual independent hidden-test execution against isolated repository states.

## 2. Research Question

Can explicit lifecycle-state orchestration improve reliability and recovery in long-horizon software-engineering missions compared with a generalist coding agent and a loosely coordinated multi-agent system, particularly when failures occur across phase boundaries?

## 3. Hypothesis

As mission horizon and cross-phase dependencies increase, explicit lifecycle state, phase-specific responsibility, evidence-based transitions, and structured recovery will improve end-to-end reliability compared with generalist and loosely coordinated agent architectures.

The hypothesis remains unchanged. The V2 result is not used to revise it toward a desired outcome.

## 4. Experimental History

### V1

V1 ran 18 tasks under Condition C only. The run used `StateAwareStubLLM`, no repository workspace (`repo_path=None`), and expected-result evaluation rather than live hidden-test execution. All 18 missions reached `RELEASE` and received evaluator passes. A separate synthetic false-release injection correctly produced evaluator divergence, validating that the divergence mechanism can detect a disagreement, but that injection was not a corpus mission and is not evidence about condition reliability.

V1 established engineering evidence for the lifecycle and evaluator harness. It did not establish real software-engineering correctness or comparative superiority.

### V2

V2 ran the same 18-task corpus once under each condition. The runner persisted trajectories, failures, evaluations, condition metadata, and aggregate metrics in `benchmarks/v2_results.json`. The executed provider was deterministic `StateAwareStubLLM`; the campaign was not a live-LLM or real-repository coding experiment.

The V2 implementation supports configurable repetitions, but the recorded campaign used one repetition. The specification proposes three repetitions for V2; that proposal was not executed here.

## 5. V1 Findings

### Measured

- Missions attempted: 18.
- Condition: C only.
- Evaluator passes: 18/18.
- Terminal releases: 18/18.
- Recorded failures: 0.
- Recovery denominator: 0.
- False-release injection: detected as designed outside the corpus.

### Interpretation

V1 demonstrates that the deterministic happy-path harness can run and persist missions and that the evaluator can represent a false-release disagreement. It does not show that the implemented changes satisfy real hidden tests in modified repositories, because the campaign used expected-result simulation and no repository workspace.

## 6. V2 Findings

### Measured outcomes

| Condition | Missions | Evaluator passes | End-to-end success | First-pass success | Terminal states | Recorded failures |
|---|---:|---:|---:|---:|---|---:|
| A | 18 | 18 | 100% | 100% | RELEASE: 18 | 0 |
| B | 18 | 18 | 100% | 100% | RELEASE: 18 | 0 |
| C | 18 | 18 | 100% | 100% | RELEASE: 18 | 0 |

Across all 54 missions:

- False-release divergences: 0.
- Recovery entries: 0.
- Rollbacks: 0.
- Phase-boundary failures: 0.
- Regression observations: 0.
- Human interventions: not recorded.
- Unnecessary transitions: not observed in the persisted failure-free trajectories.

These zero values mean “no observed cases.” They are not estimates that the corresponding underlying rates are zero.

### Trajectory structure

The persisted state paths were:

- A: `PLAN -> RELEASE` for all 18 missions; 2 events per trajectory including mission creation.
- B: `PLAN -> PLAN -> IMPLEMENT -> TEST -> VERIFY -> RELEASE` for all 18 missions; 6 events per trajectory.
- C: `PLAN -> IMPLEMENT -> TEST -> DEPLOY -> OBSERVE -> VERIFY -> RELEASE` for all 18 missions; 7 events per trajectory.

The path lengths are structural properties of the harness and condition implementations. They do not establish that longer paths improve reliability. Condition C exercised more lifecycle states, but no condition encountered a failure on which those mechanisms could be compared.

### Task complexity and category

The corpus contains 18 unique tasks across complexity levels 1–5:

| Complexity | Task count |
|---:|---:|
| 1 | 4 |
| 2 | 5 |
| 3 | 3 |
| 4 | 5 |
| 5 | 1 |

Categories are represented as follows: `feature` 2, `bugfix` 3, `api_modification` 1, `validation` 2, `test_repair` 2, `config_change` 1, `dependency_change` 1, `deployment_failure` 1, `runtime_failure` 1, `regression_recovery` 2, and `cross_phase_failure` 2.

No complexity level or category produced outcome variation: every condition and every task passed under the deterministic provider. Therefore complexity cannot establish a reliability effect in this dataset, and no category demonstrates a condition-specific advantage or failure pattern.

## 7. Data Integrity Audit

The original `benchmarks/v2_results.json` was not modified. The audit found:

- `total_missions_attempted`: 54.
- Trajectories: 54.
- Evaluations: 54.
- Condition balance: A 18, B 18, C 18.
- Task IDs: all 18 expected IDs present.
- Duplicate task-condition-repetition records: 0.
- Evaluator/trajectory terminal-state mismatches: 0.
- Missing trajectory event lists: 0.
- Invalid evaluator durations: 0; all recorded durations were non-negative.
- Campaign timestamps: `started_at < completed_at`.
- Accidental hidden-test or acceptance-test fields in the result artifact: 0.
- Condition mixing: none detected; every evaluation condition matched its trajectory condition.
- Configuration metadata: present for all three conditions, including orchestration, role count, parity controls, and step/recovery budgets.

Task category and complexity metadata are not embedded in the V2 result artifact. They were reconstructed from the separate task JSON files for this report. This is a reporting join, not a modification or repair of historical evidence.

The artifact is internally consistent for the records it contains. Its consistency does not cure the experiment's validity limitations.

## 8. Current Evidence

The directly measured evidence supports these limited statements:

1. The A/B/C campaign loop executed 54 mission runs without a persistence-count mismatch.
2. The deterministic provider produced the same evaluator outcome, `RELEASE`, for every condition-task pair.
3. The condition implementations produced different structural trajectories.
4. The independent-evaluator result representation was present for every run and did not diverge from the terminal state in this corpus.

The evidence does not support a claim that any condition is more reliable, more recoverable, more secure, or more effective on real software-engineering work.

## 9. What the Data Supports

- The shared harness can represent a fully crossed A/B/C execution over the available corpus.
- Trajectories and evaluator records can be persisted and audited for count and identity consistency.
- The current deterministic happy-path run has no observed failures or outcome separation.
- Condition A, B, and C differ in recorded orchestration structure as configured.
- The evaluator divergence mechanism exists and was exercised by a separate V1 synthetic injection.

## 10. What the Data Does Not Support

- No comparative reliability ranking.
- No causal claim that explicit lifecycle state improves success.
- No claim that evidence-gated transitions reduce false releases in realistic missions.
- No estimate of recovery success, rollback effectiveness, regression prevention, or phase-boundary reliability.
- No live-LLM generalization claim.
- No real-repository implementation correctness claim.
- No statistically supported condition effect, confidence interval, or significance result.
- No conclusion that zero observed failures imply a zero failure rate.

## 11. Identifiability Analysis

The executed V2 experiment could not distinguish the NEXUS hypothesis from the baselines.

| Hypothesis dimension | Why the current data cannot identify it |
|---|---|
| Lifecycle-state benefit | Every run followed a deterministic success path; there was no comparable invalid transition, phase confusion, or failure outcome to reveal whether explicit state prevented an error. |
| Evidence-gating benefit | No transition was challenged by missing, incorrect, or misleading evidence. The result only shows that happy-path transitions were representable. |
| Phase-specific responsibility | The specialist path was longer than the baseline paths, but all outcomes were identical and no role-conflict or handoff failure occurred. Event count cannot identify responsibility quality. |
| Structured recovery benefit | No mission entered `DIAGNOSE`, `REPAIR`, or `ROLLBACK`; recovery success has a zero denominator. |
| Phase-boundary reliability | No failure originated in one phase and surfaced in another. The phase-boundary metric has no observed cases. |
| Regression prevention | No repair followed a failing test, so no previously passing test could be lost after repair. |
| Rollback effectiveness | No rollback was requested or executed. There is no outcome contrast between successful restoration and an alternative. |
| Live reliability | A deterministic stub cannot expose provider variance, tool-call errors, prompt sensitivity, or recovery uncertainty. |
| Independent functional correctness | `repo_path=None` and expected-result simulation mean the evaluator did not execute hidden tests against each condition's modified repository state. |

The absence of failure cases is therefore an identifiability failure, not a neutral observation that favors NEXUS.

## 12. Mechanism-Level Analysis

| Mechanism | Claim | Expected observable effect | Existing evidence | Identifiable? | Required future experiment |
|---|---|---|---|---|---|
| Explicit lifecycle state | Explicit state should prevent invalid phase jumps and make long missions inspectable. | Fewer invalid transitions, fewer phase-order failures, clearer recovery routing, and reconstructable trajectories under injected faults. | State-machine unit tests verify valid/invalid transitions; C produced the full happy-path state sequence. | No for reliability; yes only for local enforcement behavior. | Compare full NEXUS with a state-enforcement ablation on paired long-horizon tasks with invalid-transition and cross-phase faults. |
| Phase-specific responsibility | Dedicated roles should reduce errors caused by one agent handling incompatible phases. | Fewer handoff, diagnosis, verification, and cross-phase failures than a generalist or loosely coordinated team under matched faults. | Agent contracts and controller mediation are tested; no V2 failures or handoff stress occurred. | No. | Hold tools/provider/tasks constant while replacing role-specialist execution with a generalist responsibility path; inject role-relevant failures and score independently. |
| Evidence-based transitions | Structured evidence should prevent unsupported releases and unsafe state changes. | Lower false-release rate and fewer invalid/unsupported transitions, especially when agent-visible evidence is incomplete or misleading. | Unit tests reject missing/wrong evidence; V1 synthetic injection validates divergence detection. | No in the corpus; no real condition comparison under misleading evidence. | Retain the same controller and tasks, disable only evidence checks, and inject stale, missing, or contradictory transition evidence. |
| Structured recovery | Bounded diagnosis, repair, verification, anti-loop, and rollback should recover more failures without infinite loops or regressions. | Higher recovery success, fewer repeated hypotheses, fewer unnecessary repairs, and bounded rollback on injected failures. | Phase 4 tests exercise recovery mechanics; V2 had zero recovery entries. | No as a V2 research effect. | Pair fault-injected missions across full NEXUS and a recovery-disabled control, with independent hidden tests and complete repair/rollback telemetry. |

No ablation was performed in Phase 8. Phase 1–7 tests are mechanism/unit/integration evidence, not a controlled causal ablation.

## 13. Ablation Design

The minimum useful set is a full-NEXUS control plus four mechanism ablations. These are designs only; they were not implemented or executed.

### A0 — Full NEXUS control

- **Unchanged:** current controller, state machine, evidence gates, specialist roles, recovery, tools, budgets, evaluator.
- **Purpose:** reference trajectory and outcome for each paired task.
- **Confounds:** ordinary run-to-run LLM variability; control must be interleaved and paired with each ablation.

### A1 — No explicit lifecycle enforcement

- **Remove:** controller-enforced state-transition graph as a decision constraint.
- **Keep:** event logging, same tools, same provider, same specialist prompts where possible, same task and evaluator.
- **Isolates:** whether explicit state enforcement itself improves phase order and failure routing.
- **Expected signature:** more invalid phase order, skipped evidence collection, or late-detected failures under long-horizon faults.
- **Primary metrics:** end-to-end success, phase-boundary failure, failed transitions, trajectory completeness.
- **Confounds:** removing enforcement changes agent freedom; record the exact permissive policy and keep logging intact.

### A2 — No evidence-gated transitions

- **Remove:** evidence predicate checks before transitions.
- **Keep:** explicit lifecycle states, controller ownership, specialist roles, tools, budgets, and recovery policy.
- **Isolates:** the value of structured evidence rather than state representation.
- **Expected signature:** increased unsupported releases, false-release divergence, and invalid transition acceptance when evidence is missing or contradictory.
- **Primary metrics:** false-release rate, evaluator pass rate, failed transitions, verification failures.
- **Confounds:** permissive transitions can alter how many downstream phases run; report both terminal outcomes and trajectory exposure.

### A3 — No phase-specific responsibility

- **Remove:** specialist role separation; use one generalist responsibility path inside an otherwise controller-owned lifecycle.
- **Keep:** explicit states, evidence gates, tool boundaries, independent evaluator, budgets, and recovery unless the task explicitly tests role behavior.
- **Isolates:** phase specialization rather than state/evidence mechanisms.
- **Expected signature:** more handoff-equivalent errors, diagnosis/repair mistakes, and regression failures on role-sensitive tasks.
- **Primary metrics:** evaluator success, recovery success, regression rate, repair attempts, phase-boundary failures.
- **Confounds:** a generalist may receive a different prompt or call count; equalize provider/model, token/step budgets, and tool access, and report cost separately.

### A4 — No structured recovery

- **Remove:** diagnosis/repair/verify orchestration, anti-loop handling, or bounded recovery as a deliberately specified control. The removal must be defined before execution; it must not silently become unlimited retry.
- **Keep:** normal lifecycle, specialist roles, evidence gates, tools, evaluator, and same failure injection.
- **Isolates:** structured recovery's contribution to failed missions.
- **Expected signature:** lower recovery success, more unresolved failures, repeated hypotheses, or rollback/failure differences.
- **Primary metrics:** recovery success, rollback frequency, repair attempts, unnecessary transitions, regression rate, end-to-end success.
- **Confounds:** a “no recovery” condition needs an explicit terminal policy so resource budget and safety remain comparable.

These ablations are not redundant if each removes one mechanism while preserving the others. A design that simultaneously removes state and evidence gating would be rejected as non-isolating because any difference could belong to either mechanism. Similarly, comparing a generalist with different tools or a larger budget would not isolate specialization.

## 14. Proposed Next Experiment

This is a design recommendation, not an executed campaign and not a statistically justified sample-size claim.

### Design

- **Unit of analysis:** one task-condition-repetition mission, with task-level paired comparisons across conditions.
- **Task count:** recommend 24–36 unique tasks initially, balanced across ordinary and failure/recovery tasks. Expand toward 50–100 only after instrumentation and pilot behavior are validated.
- **Task selection:** include existing-repository tasks as the primary mode; retain a smaller from-scratch stratum. Freeze task files, hidden tests, expected outcomes, seeds, and starting repository commits before execution.
- **Complexity:** deliberately balance levels 1–3 ordinary tasks with levels 4–5 recovery/cross-phase tasks. Do not allow a majority of easy happy paths.
- **Conditions:** A, B, C fully crossed; use identical provider/model, tools, repository snapshots, step/time budgets, evaluator, and hidden-test policy.
- **Repetitions:** recommend at least 3 live-LLM repetitions per task-condition cell as a design target, with repetition count labeled as a recommendation rather than a proof of adequacy. Deterministic repeats do not create independent observations.
- **Failure injection:** pre-register fault strata separately from ordinary difficulty: test failure after implementation, deployment failure, runtime observation failure, regression during repair, incorrect diagnosis, missing/contradictory transition evidence, and dependency/configuration failure. Each fault must specify its origin phase, detection phase, injection location, and expected terminal outcome without exposing hidden tests.
- **Evaluator:** execute independent hidden tests against a fresh isolated workspace for every terminal mission; never use task expected-results simulation as the primary live experiment scorer.
- **Hidden tests:** author before running conditions; keep inaccessible to all agent roles and baseline contexts; record only pass/fail and sanitized test result metadata in analysis artifacts.
- **Metrics:** primary end-to-end evaluator success, recovery success, phase-boundary failure, and regression rate. Secondary false-release, first-pass success, repair attempts, rollback, intervention, tool calls, execution time, LLM calls, tokens/cost, failed transitions, and unnecessary transitions.
- **Randomization/control:** randomize task order within each batch using a recorded seed; interleave conditions or use matched randomized blocks; keep repository snapshots and provider settings fixed per paired cell.
- **Reproducibility:** persist task commit/archive, dependency lock, provider/model configuration, sampling parameters, randomization seed, campaign version, trajectory, tool/action records, token usage, evaluator container identity, and failure-injection manifest.
- **Stopping criteria:** do not stop on interim success or failure. Stop only after all pre-registered cells are complete, or document an infrastructure stop with every attempted and unattempted cell reported.
- **Statistical analysis:** use paired task-level analysis because each task is run under all conditions. For binary evaluator outcomes, use a conditional/mixed-effects logistic model when the sample supports it; otherwise use exact paired comparisons such as McNemar tests for two-condition contrasts and descriptive paired differences for the three-condition design. Stratify or include complexity and fault stratum. Report effect sizes, confidence intervals, denominators, missing cells, and multiplicity handling. Select the final test before inspecting condition outcomes.

### Separating ordinary difficulty from recovery behavior

Every task should carry separate pre-registered labels for ordinary complexity and fault stratum. Analyze first-pass ordinary tasks separately from missions with injected failures. A mission that fails before a fault can be exposed should not be treated as evidence about recovery; conversely, a recovered fault should not be collapsed into ordinary success without retaining the recovery path.

## 15. Live-LLM Assessment

| Setup | Establishes | Does not establish |
|---|---|---|
| Deterministic stub | Harness wiring, state/evidence mechanics, persistence, reproducibility of deterministic paths. | LLM variance, real coding ability, realistic tool use, cost, recovery under uncertainty, or external validity. |
| Live LLM without controlled faults | Provider/model behavior and ordinary task reliability under realistic variability. | Causal recovery benefit or phase-boundary benefit if failures rarely occur. |
| Deterministic fault injection without live LLM | State-machine routing, fault classification, recovery bounds, rollback mechanics, evaluator behavior. | General live agent reliability, prompt sensitivity, provider variance, or realistic diagnosis quality. |
| Live LLM plus controlled faults | The minimum setup capable of testing the stated reliability-and-recovery hypothesis, assuming independent evaluation and sufficient instrumentation. | Universal superiority; it remains bounded by task validity, provider choice, and sample size. |

No external API was connected and no live campaign was run in Phase 8. A meaningful research claim requires at least live LLM plus controlled faults, not merely a larger deterministic stub campaign.

## 16. Metrics Audit

### Present in V2 artifact

- Total missions attempted.
- Per-condition successful evaluator missions.
- End-to-end success rate.
- False-release rate.
- Recovery success rate, with zero denominator in this run.
- Phase-boundary failure rate, with zero observed failures.
- Regression rate, with zero repair denominator.
- First-pass success rate.
- Rollback frequency.
- Recorded failure count.
- Mean recovery attempts.
- Per-mission condition, task, repetition, terminal state, recovery count, event trajectory, and failure list.
- Evaluator pass/fail, divergence, terminal state, duration field, timestamp, and container ID field.

### Missing or unusable for this V2 research claim

- Tool-call counts.
- LLM-call counts per mission and retry counts.
- Token usage and provider cost.
- Reliable execution-time aggregates; evaluator `duration_ms` exists but was zero in the recorded run and is not mission wall-clock duration.
- Human intervention events.
- Failed transition attempts.
- Verification-failure records.
- Repair-attempt records and regression-before/after test mappings.
- Independent evaluator container identity; `container_id` is null in the artifact.
- Real hidden-test execution results against final repositories.
- Complexity/category metadata inside the V2 result artifact itself.

### Metric cautions

Success and first-pass rates are essential but non-discriminative here because all cells passed. Recovery and phase-boundary rates have no meaningful numerator/denominator cases. Event count is a structural workload proxy, not a reliability metric. False-release rate is essential for evaluator integrity but cannot be interpreted from a corpus with no failed hidden evaluations. Cost and token metrics should not be inferred from provider configuration or event count.

Before a live experiment, instrumentation must persist action/tool events, rejected transitions, timestamps at mission/state boundaries, token usage, provider/model settings, cost-rate version, repair mappings, intervention events, evaluator container identity, and infrastructure-error classification.

## 17. Statistical Analysis Plan

No inferential test was applied to the current V2 artifact. The observed 18/18 versus 18/18 versus 18/18 table has no outcome contrast, and one deterministic repetition does not provide an empirical variance estimate. Confidence intervals or p-values would not repair the design limitations.

For a future live experiment, the analysis unit should remain the task-condition-repetition cell with task-level pairing. Pre-register a mixed-effects or conditional logistic analysis of evaluator success with condition, complexity, fault stratum, and task as a repeated/random effect if the sample supports it. If sparse cells prevent that model, report paired exact comparisons and descriptive effect sizes with confidence intervals. Analyze recovery outcomes only among missions that actually entered recovery, while reporting the recovery denominator and the selection mechanism.

Do not treat repeated deterministic provider runs as independent observations. Report per-task paired outcomes, condition-by-task differences, missing cells, infrastructure failures, and sensitivity analyses that include and exclude infrastructure errors.

## 18. Threats to Validity

- **Construct validity:** expected-result simulation is not execution of hidden acceptance tests against modified repositories.
- **Internal validity:** deterministic provider behavior removed the variance needed to observe condition differences; fixed task order was used rather than randomized order.
- **Statistical conclusion validity:** one repetition and zero failures do not support variance estimates or inferential comparisons.
- **Task validity:** the corpus has 18 tasks, although the V2 specification targets approximately 50–100 where feasible; many tasks are inherited V1 engineering-validation tasks.
- **Ecological validity:** no live LLM calls, real repository modifications, or live external software-engineering workload were used in the recorded V2 run.
- **Failure coverage:** no mission entered recovery, so the central cross-phase claim was untested by the campaign.
- **Condition fidelity:** A and B are implementation choices for generalist and loose coordination; alternative baseline implementations could yield different results.
- **Instrumentation validity:** important cost, action, tool, timing, and intervention fields were absent or unusable.
- **Order effects:** fixed task order may confound provider/session effects in a non-deterministic future setting; the recorded deterministic run did not expose that effect.
- **Security boundary:** the analysis did not inspect or expose hidden test implementations. The evaluator/agent separation remains a required control, but the recorded artifact's null container ID means fresh-container execution is not evidenced by this result file.

## 19. Security/Evaluator Integrity

The analysis preserved the original result artifact and did not modify benchmark scoring or hidden tests. The task loader's agent-facing path strips hidden acceptance tests and ground truth, and the Independent Evaluator remains a separate component from the Verifier. Existing security and agent-permission tests remain part of the regression suite.

However, the recorded V2 artifact does not evidence actual fresh Docker evaluator execution: `container_id` is null and `repo_path=None` was used. This is an execution-mode limitation, not a reason to weaken the isolation design. A future live campaign must verify distinct evaluator containers and persist non-secret container identity or an equivalent audit record.

## 20. Final Research Conclusion

The current evidence is **inconclusive**. Phase 8 analysis can establish that the V2 harness executed a balanced, internally consistent deterministic A/B/C run and that the conditions differed structurally. It cannot establish that NEXUS improves end-to-end reliability, recovery, phase-boundary handling, regression prevention, or rollback effectiveness.

The all-pass result is compatible with at least three explanations: the conditions are equally reliable on these tasks, the tasks and provider did not expose meaningful differences, or the simulation bypassed the failure and repository behaviors needed to observe those differences. The present data cannot distinguish among them.

## 21. Recommended Next Research Step

Do not perform ablations or statistical claims on the current all-pass stub artifact. First instrument and run a pre-registered pilot using live LLM calls, controlled failure injection, real isolated repository workspaces, fresh independent hidden-test execution, randomized/interleaved paired cells, and complete action/tool/token/timing/recovery telemetry. Then run the minimum non-redundant A0–A4 ablation set only if the pilot demonstrates that the failure strata can actually be observed and scored.

No Phase 9 or later work was started.
