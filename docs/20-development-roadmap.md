# 20 — Development Roadmap

Cross-references: all documents; this is the sequencing layer over the full specification.

## Phase 0 — Experimental Contract (~3–4 days)
**Objectives:** lock the research question, hypothesis, and experiment design before writing implementation code.
**Tasks:** finalize `01-product-requirements.md`, `16-experiment-design.md`, `19-research-and-novelty.md`; resolve or explicitly defer all DECISION REQUIRED items that affect the experiment's validity (retry budgets, condition parity rules).
**Dependencies:** none.
**Deliverables:** frozen v1 of the above docs.
**Acceptance criteria:** research question and hypothesis are stated once and not contradicted elsewhere in the doc set (spot-check cross-references).
**Risks:** scope creep into implementation before the contract is settled.
**Exit condition:** all Phase 0 documents reviewed with no open contradictions; `pyproject.toml` + `uv.lock` present at the project root (audit addition — satisfied as of this audit pass, see `25-reproducibility-plan.md`).

## Phase 1 — Execution Substrate (~1 week)
**Objectives:** build the tool layer, Docker execution engine, and Git workflow — the substrate every agent depends on.
**Tasks:** implement `filesystem`, `git`, `shell`, `docker`, `http` tools per `14-tool-execution-specification.md`; implement checkpoint/rollback per `23-git-workflow.md`; implement container lifecycle per `24-docker-execution-specification.md`.
**Dependencies:** Phase 0 complete.
**Deliverables:** working, independently-testable tool layer with security tests passing (`09-testing-plan.md` §12).
**Acceptance criteria:** path traversal, disallowed commands, and resource-limit violations are all rejected/enforced in tests.
**Risks:** Docker SDK/CLI quirks across host OSes (relevant given Windows-primary dev environment — verify WSL2 behavior early).
**Exit condition:** tool layer integration tests green.

## Phase 2 — State Machine (~1 week)
**Objectives:** implement the 12-state lifecycle with deterministic transition evaluation.
**Tasks:** implement state registry, transition evaluator, entry/exit condition checks per `13-state-machine-specification.md`; persistence wiring per `11-data-model.md`.
**Dependencies:** Phase 1 (tools needed for evidence collection).
**Deliverables:** state machine runnable with stubbed/mocked agents.
**Acceptance criteria:** every valid transition in the spec is reachable in tests; every explicitly invalid transition is rejected.
**Risks:** discovering during implementation that a transition needs evidence not yet modeled — requires updating `11-data-model.md` and `13-state-machine-specification.md` together, not divergently.
**Exit condition:** state-machine unit + integration tests green with mocked agents.

## Phase 3 — Agents (~1.5–2 weeks)
**Objectives:** implement the five agents against their formal contracts, wired to the Groq-backed LLM abstraction.
**Tasks:** implement `LLMProvider` for Groq per `05-ai-specification.md`; implement Planner, Coder, Tester, Debugger, Verifier per `12-agent-contracts.md`; wire agents into the Phase 2 state machine.
**Dependencies:** Phase 2.
**Deliverables:** a mission can run PLAN→IMPLEMENT→TEST→...→RELEASE end-to-end on a simple, hand-picked task.
**Acceptance criteria:** first successful end-to-end mission run, fully logged/persisted.
**Risks:** Groq structured-output reliability (OPEN QUESTION, `05-ai-specification.md` §6) may require more fallback-parsing work than estimated.
**Exit condition:** at least one full happy-path mission completes and is fully reconstructable from persisted events.

## Phase 4 — Recovery (~1–2 weeks)
**Objectives:** implement DIAGNOSE/REPAIR/VERIFY recovery cycle and rollback.
**Tasks:** implement recovery-attempt budget, repeated-hypothesis escalation, and ROLLBACK per `18-failure-recovery-specification.md`.
**Dependencies:** Phase 3.
**Deliverables:** a mission with an injected fault is diagnosed, repaired, and verified (or correctly rolled back if repair fails).
**Acceptance criteria:** failure-injection tests from `09-testing-plan.md` §9–10 pass.
**Risks:** recovery loop edge cases (e.g. a repair that "fixes" the target test but the Verifier's full-suite re-run reveals a regression) need careful test coverage.
**Exit condition:** recovery and rollback integration tests green.

## Phase 5 — V1 (~1–2 weeks)
**Objectives:** author and run the V1 benchmark (15–20 missions) against NEXUS only, for engineering validation.
**Tasks:** implement the Independent Evaluator (hidden-test execution in an isolated container, `benchmark_evaluations` persistence — see `15-benchmark-specification.md` §Independent Evaluation, `08-security-specification.md` §22) — this is a Phase 5 deliverable, not deferred to Phase 6/7, since the self-evaluation risk it addresses applies even to a NEXUS-only run (audit correction: an earlier revision of this roadmap only listed baseline-condition work in Phase 6, which could be misread as implying the Independent Evaluator is also Phase-6/V2-only; it is not — see `26-decision-log.md` D-014); author benchmark tasks (including hidden acceptance tests per task) per `15-benchmark-specification.md`; run them; fix bugs surfaced by real, varied missions.
**Dependencies:** Phase 4.
**Deliverables:** V1 benchmark run report (NEXUS-only), with all results — including failures and any false-release cases caught by the Independent Evaluator (`17-evaluation-metrics.md` metric #1a) — recorded.
**Acceptance criteria:** NEXUS completes the happy-path subset of V1 tasks without manual intervention; failures are correctly classified even when not recovered; every V1 mission has a corresponding `benchmark_evaluations` row, not just a `missions.status`.
**Risks:** V1 may surface state-machine or agent-contract gaps requiring a return to Phase 2/3 — this is expected and acceptable; do not skip fixing them to hit a date. A V1 run with zero false-release cases is not itself evidence the Independent Evaluator is unnecessary — it may simply mean V1's tasks weren't adversarial enough to surface the gap; do not treat an all-agreeing V1 as license to weaken or skip the evaluator in V2.
**Exit condition:** V1 benchmark fully run and reported, scored by the Independent Evaluator; do not start Phase 7 (V2) before this phase is sufficiently stable, per explicit instruction in the source spec.

## Phase 6 — Baselines (~1 week)
**Objectives:** implement Conditions A (generalist) and B (loosely coordinated multi-agent).
**Tasks:** build Condition A as a single-agent variant sharing NEXUS's tool layer; build Condition B as a free-form-coordination variant of the same five roles, also sharing the tool layer (see `16-experiment-design.md` confound mitigation).
**Dependencies:** Phase 5 (NEXUS itself stable; baselines are compared against it).
**Deliverables:** both baselines runnable against the same benchmark harness.
**Acceptance criteria:** both baselines complete at least the happy-path subset of V1 tasks.
**Risks:** ensuring genuine parity in tool access/safety boundary between conditions (§ confound risk, `16-experiment-design.md`).
**Exit condition:** all three conditions runnable through the same benchmark runner.

## Phase 7 — V2 (~2–3 weeks)
**Objectives:** expand the benchmark to 50–100 missions and run all three conditions for research evaluation.
**Tasks:** author additional tasks (especially `recovery`/`cross_phase_failure` categories per `15-benchmark-specification.md`); execute the fully-crossed A/B/C run with repetitions per `16-experiment-design.md`.
**Dependencies:** Phase 6, and Phase 5 must be sufficiently stable first (explicit ordering constraint).
**Deliverables:** full V2 trajectory dataset across all conditions.
**Acceptance criteria:** every task run under every condition, all runs persisted regardless of outcome (no selective exclusion).
**Risks:** LLM API cost/rate limits at this scale; budget and pace accordingly.
**Exit condition:** complete V2 dataset ready for analysis.

## Phase 8 — Ablation and Analysis (~1–2 weeks)
**Objectives:** run planned ablations and compute final metrics/statistical analysis.
**Tasks:** run ablations per `02-system-architecture.md` §14 (OPEN QUESTION on final ablation set, decide based on V1/V2 findings); compute metrics per `17-evaluation-metrics.md`; select and apply a statistical test per `16-experiment-design.md`.
**Dependencies:** Phase 7.
**Deliverables:** final metrics report, with confidence intervals/significance where applicable, and a written discussion honestly stating whether H1 was or was not supported.
**Acceptance criteria:** report includes total_missions_attempted denominators for every rate (per `17-evaluation-metrics.md`), and does not omit unfavorable results.
**Risks:** temptation to over-interpret a small or noisy effect — mitigated by pre-committing to the analysis plan in Phase 0/`16-experiment-design.md` before seeing results.
**Exit condition:** final report delivered; project's research question is answered with evidence, whichever way it points.
