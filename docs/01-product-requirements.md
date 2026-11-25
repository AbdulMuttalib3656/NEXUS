# 01 — Product Requirements

## 1. Executive Summary

NEXUS is a phase-aware autonomous software-engineering orchestrator. It executes long-horizon software-engineering missions (feature implementation, bug fixing, deployment, failure recovery) by moving through an explicit lifecycle state machine, using specialized agents bound to each phase, and gating transitions on collected evidence rather than agent self-report.

NEXUS exists both as an engineering artifact (a working orchestrator) and as a research vehicle (a controlled experiment testing whether explicit lifecycle orchestration improves reliability over generalist and loosely coordinated multi-agent baselines).

## 2. Product Vision

Provide a software-engineering agent architecture where mission state, phase responsibility, and recovery are explicit and inspectable — not implicit in an LLM's running context — so that long missions with many steps and potential cross-phase failures remain reliable and diagnosable.

## 3. Problem Statement

Generalist single-agent coding systems and loosely coordinated multi-agent systems tend to lose reliability as mission horizon grows: context drifts, failures that originate in one phase (e.g. implementation) surface in a later phase (e.g. deployment) without a structured path back, and there is no persistent, inspectable record of *why* a transition occurred. This makes long-horizon missions brittle and hard to debug.

## 4. Research Problem

**Research question:** Can explicit lifecycle-state orchestration improve reliability and recovery in long-horizon software-engineering missions compared with a generalist coding agent and a loosely coordinated multi-agent system, particularly when failures occur across phase boundaries?

**Primary hypothesis (canonical wording — preserved verbatim across all audit passes):** "As mission horizon and cross-phase dependencies increase, explicit lifecycle state, phase-specific responsibility, evidence-based transitions, and structured recovery will improve end-to-end reliability compared with generalist and loosely coordinated agent architectures." See `16-experiment-design.md` §Hypotheses for the formal H0/H1 statement and `19-research-and-novelty.md` for full research positioning.

This is a PRODUCT/RESEARCH boundary document — see `19-research-and-novelty.md` and `16-experiment-design.md` for the full research treatment. This document only states the question and hypothesis; it does not answer them.

## 5. Target Users

- AI/software engineering researchers evaluating agent orchestration strategies
- Engineers building autonomous coding agents who need a reference architecture for phase-gated execution
- The project author, as a portfolio/research demonstration (ASSUMPTION, given prior stated project pattern)

## 6. Target Use Cases

1. Run a bounded software-engineering mission against an existing Git repository (primary).
2. Run a bounded software-engineering mission from a natural-language spec, from scratch (secondary).
3. Inject a fault and observe NEXUS diagnose, repair, and verify recovery.
4. Run the same mission set against Condition A (generalist), Condition B (loose multi-agent), and Condition C (NEXUS) and compare reliability metrics.
5. Inspect the full mission trajectory (state transitions, agent actions, tool calls, evidence) after the fact.

## 7. User Journeys

**Journey 1 — Run a mission:** User submits a mission (repo + task + acceptance criteria) via API/dashboard → NEXUS moves through PLAN → IMPLEMENT → TEST → DEPLOY → OBSERVE → RELEASE → user reviews the diff, test results, and mission timeline.

**Journey 2 — Recovery:** A test fails during TEST → NEXUS transitions to DIAGNOSE → REPAIR → VERIFY → RELEASE (or ROLLBACK/FAILED if repair does not succeed within retry limits) → user reviews failure evidence and repair diff.

**Journey 3 — Benchmark run (V2 scope):** Researcher triggers a benchmark suite across all three conditions → NEXUS records trajectories for each run → each run is scored by the Independent Evaluator against hidden acceptance tests → evaluation layer computes metrics → researcher reviews results (no claims made until this journey is actually executed). See §"Corrected V1/V2 Boundary" below for the V1 equivalent (NEXUS/Condition C only).

## 8. Functional Requirements

- FR1: Accept a mission definition (existing-repo or from-scratch mode) via API.
- FR2: Execute the mission through the defined lifecycle state machine (`13-state-machine-specification.md`).
- FR3: Dispatch phase-appropriate work to the corresponding specialized agent (`12-agent-contracts.md`).
- FR4: Mediate all agent actions through a permissioned tool layer (`14-tool-execution-specification.md`).
- FR5: Evaluate transition gates using collected evidence, not agent self-report.
- FR6: Persist full mission trajectory (states, actions, tool calls, evidence, failures, repairs) to PostgreSQL.
- FR7: Detect, classify, and attempt structured recovery from failures (`18-failure-recovery-specification.md`).
- FR8: Support Docker-isolated execution of generated/modified code.
- FR9: Support Git-based checkpointing and rollback.
- FR10: Expose mission status, timeline, and evidence via API and dashboard.
- FR11: Run controlled benchmark missions across three experimental conditions.
- FR12: Compute evaluation metrics from raw trajectory events.

## 9. Non-Functional Requirements

- NFR1: Runs on a standard developer machine (no GPU required — see `03-hardware-specification.md`).
- NFR2: LLM provider is abstracted; Groq is the initial provider (`05-ai-specification.md`).
- NFR3: No agent action bypasses tool permission checks.
- NFR4: Every mission is reconstructable from its event history (`22-observability-specification.md`).
- NFR5: Original repository state is never destroyed without a recoverable checkpoint.

## 10. Research Requirements

- RR1: The benchmark and experiment design must be capable of disproving the primary hypothesis.
- RR2: Conditions A, B, and C must hold model/provider, tools, environment, and evaluation methodology constant to the extent practical.
- RR3: No selective removal of failed runs from result sets.
- RR4: All metrics must be defined by explicit formula before results are collected (`17-evaluation-metrics.md`).

## 11. Reliability Requirements

- End-to-end mission success must be measured, not assumed.
- Recovery attempts are bounded (see `18-failure-recovery-specification.md` for exact limits — DECISION REQUIRED on final numeric values, defaults proposed there).
- State transitions must be deterministic wherever the transition logic does not require LLM judgment.

## 12. Security Requirements

See `08-security-specification.md` in full. Summary constraints:
- No unrestricted host shell execution.
- All generated/modified code executes inside Docker.
- Secrets never committed; `.env` excluded via `.gitignore`.
- LLM output is never the sole enforcement mechanism for a security-relevant decision.

## 13. Performance Requirements

- No hard real-time constraints. Mission execution time is tracked as a metric, not gated by an SLA in V1 (ASSUMPTION).
- Docker execution steps must have configurable timeouts (see `24-docker-execution-specification.md`).

## 14. Observability Requirements

Every mission must produce a complete, ordered event trail: state transitions, agent actions, tool calls, evidence, failures, repairs, verifications, and outcome — sufficient to reconstruct the mission for debugging and for the downstream HORIZON project (see `22-observability-specification.md`, `35` in the source prompt).

## 15. Reproducibility Requirements

Every experimental run must record enough metadata (model, prompt versions, tool versions, repository commit, Docker image digest, configuration) to be reproduced. See `25-reproducibility-plan.md`.

## 16. Scope

**In scope (V1 — engineering validation, NEXUS/Condition C only):**
- Existing-repository missions (primary) and from-scratch missions (secondary)
- 5 agents: Planner, Coder, Tester, Debugger, Verifier
- 12-state lifecycle state machine
- Docker-isolated execution
- Git-based checkpointing
- Groq-backed LLM layer, provider-agnostic interface
- FastAPI backend, PostgreSQL persistence
- Practical engineering dashboard
- Independent Evaluator with hidden acceptance tests (see `15-benchmark-specification.md` §Independent Evaluation) — mandatory even in V1, so V1 itself does not fall into the self-evaluation trap
- V1 benchmark: 15–20 missions, NEXUS (Condition C) only — see §Corrected V1/V2 Boundary below

**In scope (V2, later phase — full research evaluation, Conditions A/B/C):**
- Condition A (generalist) and Condition B (loosely coordinated multi-agent) baselines, built in Development Roadmap Phase 6
- 50–100 mission benchmark, fully crossed across Conditions A/B/C
- Full statistical experiment analysis
- Ablation studies (`02-system-architecture.md` §14)

### Corrected V1/V2 Boundary (audit correction)

An earlier revision of this document and of `16-experiment-design.md` implied V1 already exercises all three conditions ("V1 benchmark executable end-to-end across all three conditions" in a prior §22, and "Run every task under every condition" in a prior `16-experiment-design.md` §Experimental Procedure). This was a contradiction with `20-development-roadmap.md`'s explicit phasing (Phase 5 = V1 = NEXUS-only; Phase 6 = build baselines; Phase 7 = V2 = fully-crossed A/B/C) and has been corrected throughout this document set. The authoritative statement is:

- **V1 answers:** "Can we build a reliable, reproducible end-to-end NEXUS system?" — NEXUS (Condition C) only, 15–20 missions, real repositories, real Git operations, real code execution, real tests, real Docker execution, real failures, real recovery, complete mission traces, scored by the Independent Evaluator. **V1 makes no claim, implicit or explicit, that NEXUS is superior to a generalist or loosely-coordinated alternative** — no baseline exists yet to compare against (Condition A/B are Phase 6 work), so no comparative statement is possible from V1 data, and none should be inferred from a clean V1 run. A successful V1 run demonstrates that NEXUS *works*, not that NEXUS *wins*.
- **V2 answers:** "Does explicit lifecycle orchestration and structured recovery actually improve reliability?" — Conditions A, B, and C, 50–100 missions where feasible, multiple complexity levels, multiple failure types, repeated runs, ablations, statistical analysis. Comparative and superiority claims — including a possible finding of *no improvement* or *degradation* relative to A/B, both of which the experiment (`16-experiment-design.md`) is explicitly designed to be capable of showing — are a V2-only matter.

## 17. Out-of-Scope Items

- Kubernetes / distributed control plane
- Unrestricted autonomous cloud deployment
- 10+ agent systems
- Custom LLM training or foundation model
- Large microservice architecture
- Complex observability platform (beyond what's specified)
- Unrestricted host shell access
- Complicated human-approval workflows
- HORIZON itself (NEXUS only produces data HORIZON could later consume)

## 18. Constraints

- Must run without GPU.
- Must not require a specific paid infrastructure beyond an LLM API key and Docker.
- GitHub is optional; local Git is required.

## 19. Priorities

1. Correctness and reliability of the state machine and recovery logic
2. Security of tool/Docker execution
3. Observability / reproducibility of trajectory data
4. Benchmark validity
5. Dashboard polish (explicitly lower priority — see source prompt §10)

## 20. Assumptions

- ASSUMPTION: Single-user, non-multi-tenant system for V1 (no auth strategy required beyond a simple API key — see DECISION REQUIRED in `07-api-specification.md`).
- ASSUMPTION: Benchmark tasks are authored by the project owner, not crowdsourced.
- ASSUMPTION: Groq's tool-use / structured-output support is sufficient for agent contracts (verify against current Groq docs before implementation — OPEN QUESTION).

## 21. Success Criteria

- NEXUS completes V1 benchmark missions end-to-end without manual intervention in the happy path.
- Recovery logic successfully repairs at least some injected faults (no target percentage claimed in advance — that would be fabricating a result).
- Full trajectory reconstruction is possible for 100% of benchmark runs.

## 22. Acceptance Criteria

- All 12 states implemented with defined entry/exit conditions.
- All 5 agents implement their formal contract.
- Docker isolation enforced for all code execution.
- Independent Evaluator operational, with hidden acceptance tests never exposed to any agent (see `15-benchmark-specification.md` §Independent Evaluation).
- V1 benchmark executable end-to-end for NEXUS (Condition C) only — see §Corrected V1/V2 Boundary above.
- V2 benchmark executable end-to-end across all three conditions (Phase 7, after Phase 6 baselines exist).

## 23. Risks

- LLM provider API instability or rate limits during benchmark runs.
- Agent contracts may need revision once real model behavior is observed (structured-output reliability is an OPEN QUESTION until tested).
- Scope creep risk: the dashboard or benchmark scale could expand beyond V1 bounds — mitigated by explicit non-goals (§38 of source spec).
- Risk that the state machine's determinism claims don't hold once LLM-dependent transition judgments are added — mitigated by clearly separating deterministic vs LLM-assisted gates (`13-state-machine-specification.md`).

## 24. Open Questions

- OPEN QUESTION: Exact statistical test(s) for V2 experiment analysis — deferred to `16-experiment-design.md`, pending V2 sample size.
- OPEN QUESTION: Whether from-scratch missions need a different evidence model than existing-repo missions.
- OPEN QUESTION: Final numeric retry/timeout limits — proposed defaults are in `18-failure-recovery-specification.md` and `21-configuration-specification.md`, marked DECISION REQUIRED.
