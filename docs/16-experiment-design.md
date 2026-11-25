# 16 — Experiment Design

Cross-references: `19-research-and-novelty.md`, `15-benchmark-specification.md`, `17-evaluation-metrics.md`.

## Experimental Conditions

- **Condition A — Generalist single agent:** one agent, full tool access (within the same security boundary as NEXUS — Docker isolation still applies), no phase separation, no explicit state machine. Given the mission description and acceptance criteria, it works until it declares completion or exhausts a step/time budget.
- **Condition B — Loosely coordinated multi-agent:** the same five roles (Planner, Coder, Tester, Debugger, Verifier) as NEXUS, but coordinated via free-form message passing / a shared scratchpad rather than an explicit state machine with evidence-gated transitions. Agents decide amongst themselves when to hand off.
- **Condition C — NEXUS:** the full phase-aware orchestrator as specified in this document set.

## Controls Held Constant Across Conditions

- Same underlying LLM provider and model.
- Same tool implementations and permission boundaries (Docker isolation, filesystem jail, command allowlist) — the *safety* boundary is constant; what differs is *orchestration*, not raw capability.
- Same benchmark tasks, same initial repository states.
- Same evaluation methodology (`17-evaluation-metrics.md`), computed identically from each condition's persisted trajectory.
- Same maximum wall-clock/step budget per mission, so no condition wins simply by being allowed to run longer (DECISION REQUIRED: exact budget, proposed equal to NEXUS's worst-case configured timeouts summed across states).

## Independent Variables

- Orchestration architecture (A / B / C) — the primary manipulated variable.
- Mission complexity level (1–5) and category — used to test the hypothesis's specific claim about performance under increasing horizon/cross-phase complexity.

## Dependent Variables

Defined precisely in `17-evaluation-metrics.md`; primarily: end-to-end success rate, recovery success rate, phase-boundary failure rate, regression rate, plus secondary efficiency metrics (tool calls, LLM calls, tokens, time, cost).

## Hypotheses

**Canonical hypothesis statement (audit pass 3 — verbatim, preserved unchanged across passes per the source audit's explicit instruction not to alter the research direction):** "As mission horizon and cross-phase dependencies increase, explicit lifecycle state, phase-specific responsibility, evidence-based transitions, and structured recovery will improve end-to-end reliability compared with generalist and loosely coordinated agent architectures."

- **H0 (null):** none of the four named mechanisms (explicit lifecycle state, phase-specific responsibility, evidence-based transitions, structured recovery) — individually or jointly, as instantiated in Condition C — has an effect on end-to-end reliability or recovery success relative to Conditions A/B, controlling for mission complexity.
- **H1 (primary):** as mission horizon and cross-phase dependencies increase, Condition C (which instantiates all four mechanisms together) produces higher end-to-end reliability and recovery success than Conditions A and B.

**Precision note (audit correction):** an earlier revision of this section summarized H1 as "NEXUS (C) produces higher end-to-end reliability than A and B," which is directionally correct but drifts from the canonical wording above by naming the *system* (NEXUS) rather than the *mechanisms* (explicit lifecycle state, phase-specific responsibility, evidence-based transitions, structured recovery) as the causal factor under test. This matters for the ablation studies specifically (`02-system-architecture.md` §14): the point of ablations A–D is to determine *which* mechanism(s), if any, drive an observed NEXUS-vs-baseline difference — a "NEXUS wins" framing collapses that distinction, while the canonical wording keeps it explicit that the mechanisms, not the NEXUS label, are what's being tested. Restored to mechanism-explicit phrasing here.

The experiment must be capable of showing H1 is false (e.g. if B matches or beats C, or if C's advantage does not grow with complexity level) — and must also be capable of showing which specific mechanism(s) do or don't contribute, via the ablation studies (§Ablation Study below), rather than only an aggregate NEXUS-vs-baseline verdict.

## Experimental Procedure

**Scope correction (audit correction):** the fully-crossed A/B/C procedure below describes **V2 only**. V1 (15–20 missions) runs Condition C (NEXUS) exclusively, as engineering validation, and does not exercise Conditions A or B — those baselines are not built until Development Roadmap Phase 6. An earlier revision of this section read as if V1 already ran all three conditions ("run every task under every condition"); this was a contradiction with `20-development-roadmap.md`'s phasing and `15-benchmark-specification.md`'s V1/V2 split, corrected here — see `26-decision-log.md` D-013.

**V1 procedure (engineering validation, Condition C only):**
1. Freeze the V1 task set (15–20 tasks) per `15-benchmark-specification.md`.
2. Run every task once under Condition C (NEXUS) only.
3. Score every run via the Independent Evaluator (`15-benchmark-specification.md` §Independent Evaluation) — hidden acceptance tests apply even in V1, since the self-evaluation risk exists regardless of whether a comparative claim is being made.
4. Persist full trajectories for every run regardless of outcome.
5. Report all runs, including failures — no selective exclusion. No comparative or statistical claim is made from V1 data (see `17-evaluation-metrics.md` §Aggregation Methodology).

**V2 procedure (research evaluation, fully-crossed A/B/C):**
1. Freeze the V2 task set (50–100 tasks) before any condition is run, per `15-benchmark-specification.md`.
2. Run every task under every condition (A, B, C) — a fully crossed design, not a subset.
3. Score every run via the same Independent Evaluator mechanism used in V1, applied identically across all three conditions (a control variable — see §Controls Held Constant Across Conditions above).
4. Persist full trajectories for every run regardless of outcome.
5. Compute metrics only after all runs complete — no early stopping based on interim results.
6. Report all runs, including failures — no selective exclusion (research requirement RR3, `01-product-requirements.md`).

## Randomization

DECISION REQUIRED: task execution order within a condition should be randomized per run-batch to reduce ordering effects (e.g. LLM provider load varying over the session). No randomization is needed in task *assignment*, since every condition runs every task (fully crossed, not randomly sampled).

## Repetitions

DECISION REQUIRED: V1 runs each task once per condition given cost/time constraints (engineering validation, not statistical claim). V2 should run each task multiple times per condition (proposed: 3 repetitions) to characterize variance, given LLM non-determinism — exact repetition count is an OPEN QUESTION pending V1 cost/time observations.

## Statistical Analysis

OPEN QUESTION, deferred pending V2 sample size and observed variance: candidate approaches include a mixed-effects logistic regression (success/failure ~ condition + complexity_level, with task as a random effect) or, more simply, a chi-square/Fisher's exact test per complexity level if the effective sample size is small. No specific test is committed to here to avoid implying a result before data exists.

## Confidence Intervals / Significance Testing

To be computed by the Evaluation layer once V2 data exists, using whichever test is selected above. Not fabricated or estimated in advance.

## Threats to Validity

- **Internal validity:** LLM non-determinism across repeated runs of the "same" condition; mitigated by repetitions (V2) and by fixing temperature/seed where the provider supports it.
- **Construct validity:** "reliability" is operationalized via the metrics in `17-evaluation-metrics.md` — a different operationalization could yield different conclusions; this is acknowledged, not hidden.
- **External validity:** benchmark tasks are authored by the project owner and may not represent the full space of real-world software-engineering missions (see `15-benchmark-specification.md` authoring notes).
- **Condition B fidelity:** a "loosely coordinated multi-agent" baseline is itself a design choice; a different loose-coordination implementation might perform differently. This is flagged explicitly in `19-research-and-novelty.md` as a limitation, not glossed over.
- **Confound risk:** if Condition A or B is implemented with meaningfully different tool-calling ergonomics than C, an observed difference could reflect implementation quality rather than the architectural hypothesis. Mitigation: share as much underlying code (tool implementations, LLM client) as possible across all three conditions, varying only the orchestration layer.

## Ablation Study

See `02-system-architecture.md` §14 for the full ablation table (A: no explicit lifecycle state, B: no structured recovery, C: no phase-specific specialization, D: no evidence-based transition gating, E: full NEXUS control) and the essential-vs-optional prioritization if V2's sample size cannot support all five. Ablations run in Development Roadmap Phase 8, after the main A/B/C comparison, since they require NEXUS's own components to be individually disableable — a V1/V2-stability precondition, not a parallel track.

## Non-Fabrication Clause

No results, confidence intervals, or comparative claims exist until the corresponding benchmark run has actually been executed and its trajectories persisted. This document defines the design only.
