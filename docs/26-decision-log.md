# 26 — Decision Log

Format per entry: Decision / Date / Context / Options Considered / Decision / Reason / Tradeoffs / Consequences / Status.

---

### D-001: Primary implementation language
- **Date:** initial specification
- **Context:** need a language with strong AI/LLM tooling ecosystem, matching the author's stated skills.
- **Options considered:** Python, TypeScript/Node.js, Go.
- **Decision:** Python.
- **Reason:** strongest LLM-tooling ecosystem (structured output, provider SDKs), matches author's stated background (FastAPI, RAG systems).
- **Tradeoffs:** async ergonomics are slightly more work than a Node-native approach; accepted.
- **Consequences:** backend, agents, tools, evaluation all in Python.
- **Status:** decided.

### D-002: Backend framework
- **Date:** initial specification
- **Context:** need an async-capable, well-documented API framework.
- **Options considered:** FastAPI, Flask, Django REST Framework.
- **Decision:** FastAPI.
- **Reason:** native async support, automatic schema validation/generation, matches author's stated FastAPI experience.
- **Tradeoffs:** none significant for this project's scale.
- **Consequences:** `07-api-specification.md` built around FastAPI conventions.
- **Status:** decided.

### D-003: Database
- **Date:** initial specification
- **Context:** need durable, queryable, relational storage for trajectory data.
- **Options considered:** PostgreSQL, SQLite, MongoDB.
- **Decision:** PostgreSQL.
- **Reason:** relational structure fits the mission/state/action/evidence schema well (`11-data-model.md`); JSONB support handles semi-structured evidence fields; mature, well-understood.
- **Tradeoffs:** requires running a DB service (vs SQLite's zero-config) — acceptable given Docker Compose is already required.
- **Consequences:** `10-deployment-plan.md` includes a Postgres container.
- **Status:** decided.

### D-004: Execution isolation mechanism
- **Date:** initial specification
- **Context:** NEXUS executes agent/repo-authored code; must not run it unrestricted on the host.
- **Options considered:** Docker containers, gVisor/firecracker microVMs, plain OS-level sandboxing (e.g. `chroot`).
- **Decision:** Docker containers.
- **Reason:** widely available, sufficient isolation for this threat model, matches "no GPU/no exotic infra" hardware constraint.
- **Tradeoffs:** less isolation than a microVM approach; accepted given the threat model (research/portfolio project, not a multi-tenant production service).
- **Consequences:** `24-docker-execution-specification.md`.
- **Status:** decided.

### D-005: Repository management approach
- **Date:** initial specification
- **Context:** need checkpoint/rollback without depending on a specific hosting provider.
- **Options considered:** local Git only, GitHub API-dependent workflow.
- **Decision:** local Git required; GitHub optional.
- **Reason:** keeps the system runnable entirely offline/locally and avoids a hard external dependency for reproducibility.
- **Tradeoffs:** no built-in PR-based review workflow in V1.
- **Consequences:** `23-git-workflow.md`.
- **Status:** decided.

### D-006: Initial LLM provider
- **Date:** initial specification
- **Context:** need an API-based inference provider, no local GPU.
- **Options considered:** Groq, OpenAI, Anthropic API, local inference.
- **Decision:** Groq, behind a provider-agnostic abstraction.
- **Reason:** per explicit source-spec instruction; fast inference, cost-effective for iterative benchmark runs.
- **Tradeoffs:** structured-output/tool-calling maturity relative to other providers is an OPEN QUESTION to verify at implementation time.
- **Consequences:** `05-ai-specification.md`; provider swap must not require redesigning agent contracts.
- **Status:** decided, with the abstraction requirement as a hard constraint.

### D-007: Provider-agnostic LLM abstraction
- **Date:** initial specification
- **Context:** avoid coupling the research contribution to a specific vendor.
- **Options considered:** direct Groq SDK usage throughout, vs a common `LLMProvider` interface.
- **Decision:** common interface (`LLMProvider` Protocol).
- **Reason:** explicit source-spec requirement; also good engineering practice given provider landscape volatility.
- **Tradeoffs:** slightly more upfront abstraction work.
- **Consequences:** `05-ai-specification.md` §1–2.
- **Status:** decided.

### D-008: Number and identity of specialized agents
- **Date:** initial specification
- **Context:** need phase-appropriate responsibility separation without over-proliferating agents (non-goal: 10+ agents).
- **Options considered:** 3 agents (Planner/Coder/Verifier), 5 (as chosen), 8+ (finer-grained roles per state).
- **Decision:** 5 agents: Planner, Coder, Tester, Debugger, Verifier.
- **Reason:** maps cleanly to the SDLC phases while keeping the system inspectable; matches explicit source-spec role list.
- **Tradeoffs:** some states (DEPLOY, OBSERVE, RELEASE, ROLLBACK) are controller-driven rather than agent-driven — accepted as appropriate, since these are more mechanical/deterministic than reasoning-heavy.
- **Consequences:** `12-agent-contracts.md`.
- **Status:** decided.

### D-009: Explicit lifecycle state machine
- **Date:** initial specification
- **Context:** this is the core research variable (Condition C vs A/B).
- **Options considered:** implicit agent memory/free-form coordination (matches Condition B) vs explicit FSM (chosen for NEXUS/Condition C).
- **Decision:** explicit FSM for NEXUS.
- **Reason:** this is the thing being tested — not adopting it would remove the research question.
- **Tradeoffs:** more upfront engineering (state definitions, transition evaluator) vs a more flexible but less inspectable free-form approach.
- **Consequences:** `13-state-machine-specification.md`.
- **Status:** decided.

### D-010: Deterministic transition gates
- **Date:** initial specification
- **Context:** avoid the LLM being the sole arbiter of mission progress (hallucination risk).
- **Options considered:** trust agent self-report of success, vs require independently-checkable evidence.
- **Decision:** evidence-gated transitions; LLM judgment is treated as evidence input to deterministic transition logic, never as the transition decision itself.
- **Reason:** directly addresses the hallucination-handling requirement (`05-ai-specification.md` §12) and is central to the research contribution (`19-research-and-novelty.md` §5).
- **Tradeoffs:** requires deterministic evidence to exist for every gate — a small number of gates (e.g. Planner's "is this plan complete") are necessarily LLM-assisted judgments, documented as such rather than pretending full determinism.
- **Consequences:** `13-state-machine-specification.md` §Determinism.
- **Status:** decided.

### D-011: Controlled benchmark design
- **Date:** initial specification
- **Context:** need a benchmark capable of falsifying the hypothesis, not just demonstrating NEXUS.
- **Options considered:** NEXUS-only demonstration benchmark, vs fully-crossed A/B/C comparison.
- **Decision:** fully-crossed A/B/C comparison, staged as V1 (engineering validation, NEXUS-only... note: see consequence below) then V2 (full A/B/C research run).
- **Reason:** a NEXUS-only benchmark cannot support the comparative research claim; the source spec requires falsifiability.
- **Tradeoffs:** significant additional engineering (Phase 6 baselines) before any comparative result exists.
- **Consequences:** `20-development-roadmap.md` Phases 5–8; `16-experiment-design.md`.
- **Status:** decided. **Correction note:** V1 (Phase 5) is NEXUS-only per the roadmap; baselines (Condition A/B) are built in Phase 6 and the full A/B/C comparison happens in Phase 7 (V2) — this is intentional sequencing, not a contradiction of "fully-crossed," since V1's purpose is explicitly engineering validation, not the research comparison itself.

### D-012: Generalist + loosely-coordinated multi-agent baselines
- **Date:** initial specification
- **Context:** need baselines that isolate what NEXUS's explicit orchestration actually contributes, beyond just "having multiple specialized roles."
- **Options considered:** compare only against a generalist single agent; compare only against a different FSM design; compare against both a generalist AND a loosely-coordinated same-roles baseline (chosen).
- **Decision:** both Condition A (generalist) and Condition B (loosely-coordinated, same five roles).
- **Reason:** Condition B specifically isolates the FSM/evidence-gating variable from the "specialized roles help" variable, per `19-research-and-novelty.md` §7's identified research gap.
- **Tradeoffs:** more implementation work (two baselines instead of one); explicitly flagged confound risk if Condition B isn't implemented with genuine fidelity (`16-experiment-design.md` §Threats to Validity).
- **Consequences:** `20-development-roadmap.md` Phase 6.
- **Status:** decided.

### D-013: Repository source representation (audit correction)
- **Date:** audit pass 2
- **Context:** an earlier revision of `07-api-specification.md`, `15-benchmark-specification.md`, and `README.md` used a single field, `repository_url`, for both a local filesystem path and a remote Git URL (the README's own example passed a local path into a field literally named "URL"). This is exactly the ambiguity flagged in the second audit prompt's §6: "The API/schema must NOT incorrectly call a local filesystem path a 'repository URL'."
- **Options considered:** (a) leave `repository_url` and document that it accepts either a path or a URL informally; (b) split into two separate optional fields (`repository_path`, `repository_url`) with a validation rule that exactly one is set; (c) a typed `repository_source: {type, path, url}` object (chosen).
- **Decision:** typed `repository_source` object: `{ "type": "local_path" | "git_url", "path": "string | null", "url": "string | null" }`, with a validation rule that the field matching `type` is set and the other is null.
- **Reason:** option (a) preserves the naming bug the audit explicitly flagged; option (b) is workable but leaves the "which one is authoritative if both are somehow set" ambiguity implicit, whereas the typed object makes the discriminant explicit and machine-checkable.
- **Tradeoffs:** a slightly more verbose request payload than a single string field; accepted, since correctness/clarity here directly affects reproducibility (`25-reproducibility-plan.md` §Repository State) and GitHub-optionality (`01-product-requirements.md` §18) claims elsewhere in the spec.
- **Consequences:** `07-api-specification.md` §3, `11-data-model.md` `missions` table, `12-agent-contracts.md` Planner input, `15-benchmark-specification.md` task format, `README.md` example — all updated in this audit pass to use the same shape.
- **Status:** decided.

### D-014: Independent Evaluator with hidden acceptance tests (audit correction)
- **Date:** audit pass 2
- **Context:** an earlier revision of the specification let the Verifier's independent full-test-suite re-run stand in as the final authority on mission/benchmark success. But that suite (written or targeted by the Tester/Debugger, both NEXUS-internal agents) is not actually independent of the system being evaluated — a self-evaluation risk. This gap was surfaced by the second audit prompt's §5 mandatory correction, and is now further substantiated by TeamBench (Kim et al., 2026), which found that a Verifier role under prompt-only/self-evaluation approved 49% of submissions that failed an independent deterministic grader — direct empirical evidence the risk is real and material, not hypothetical (see `19-research-and-novelty.md` §2).
- **Options considered:** (a) leave the Verifier's re-run as the sole success signal, documenting the limitation; (b) add an LLM-based "judge" agent, separate from the Verifier, to provide a second opinion; (c) add a fully separate, hidden, human-authored acceptance-test layer, architecturally walled off from every agent, scored by a dedicated Independent Evaluator component (chosen).
- **Reason for rejecting (a):** fails the audit's explicit mandatory-correction requirement and leaves the research metrics (`17-evaluation-metrics.md` end-to-end success rate) measuring agent self-report, undermining any comparative claim in `16-experiment-design.md`.
- **Reason for rejecting (b):** an LLM judge is still an LLM whose own reliability is itself in question (SWE-Cycle's SWE-Judge — see `19-research-and-novelty.md` §2 — exists partly because pure unit-test scoring has known gaps, but introduces its own judge-reliability questions); simpler, deterministic hidden tests avoid stacking one uncertain-reliability mechanism on another for V1.
- **Decision:** (c) — hidden acceptance tests stored in `benchmark_tasks.hidden_acceptance_tests`, never included in any agent-context-assembly path, scored post-`RELEASE` by a dedicated Independent Evaluator in its own fresh Docker container, recorded in a new `benchmark_evaluations` table distinct from `test_results`/`verifications`.
- **Tradeoffs:** more implementation work (a new component, a new table, new access-control enforcement — `08-security-specification.md` §22); hidden tests must be authored for every benchmark task, increasing task-authoring cost (`15-benchmark-specification.md` §Task Authoring Notes); no partial credit or judge-based nuance (unlike SWE-Judge) — accepted as a deliberate simplicity/reproducibility tradeoff, noted as a real capability gap relative to SWE-Cycle in `19-research-and-novelty.md` §12.
- **Consequences:** `02-system-architecture.md` §1/§12/§13, `08-security-specification.md` §22, `09-testing-plan.md` §13, `11-data-model.md` (`benchmark_evaluations`, `benchmark_tasks.hidden_acceptance_tests`), `12-agent-contracts.md` Verifier + Cross-Cutting Rules, `13-state-machine-specification.md` VERIFY/RELEASE, `15-benchmark-specification.md` §Independent Evaluation, `16-experiment-design.md` (Independent Evaluator applied identically across A/B/C as a control variable), `17-evaluation-metrics.md` metric #1 + new metric #1a, `19-research-and-novelty.md` throughout, `AGENTS.md` (never expose hidden tests).
- **Status:** decided.

### D-015: ABC-Bench research-accuracy correction (audit pass 3)
- **Date:** audit pass 3
- **Context:** an earlier revision of `19-research-and-novelty.md` (from audit pass 2) stated that "ABC-Bench" as a software-engineering benchmark did not appear to exist, and that only an unrelated biosecurity benchmark shared the acronym. This was factually incorrect — ABC-Bench: Benchmarking Agentic Backend Coding in Real-World Development (Yang et al., Findings of ACL 2026, arXiv:2601.11077) is a real, directly relevant, recently-published benchmark that a more thorough search surfaces. It is a strong match to NEXUS on two specific points: (a) its evaluation lifecycle spans repository exploration through containerized deployment and external API testing, closely mirroring NEXUS's own DEPLOY/OBSERVE-inclusive lifecycle scope, and (b) its scoring uses externally-generated, agent-independent end-to-end tests, the same architectural principle as NEXUS's Independent Evaluator (D-014).
- **Options considered:** (a) quietly fix the earlier claim without flagging that an error occurred; (b) explicitly document the correction, what was wrong, and why, directly in `19-research-and-novelty.md` (chosen).
- **Reason:** `01-product-requirements.md`'s explicit instruction not to invent research results, and this document's own stated standards, apply symmetrically to *incorrectly denying* a real result exists — presenting unwarranted confidence that something doesn't exist is a research-accuracy failure of the same kind as fabricating that something does. Silently fixing it without acknowledgment would repeat the pattern of unflagged, confident claims this document exists to avoid.
- **Tradeoffs:** none material — the correction strengthens rather than weakens NEXUS's research positioning, since ABC-Bench turns out to validate two of NEXUS's own design choices (lifecycle scope, external scoring) rather than undermine them.
- **Consequences:** `19-research-and-novelty.md` §1 (source list + explicit correction note), §2 (full 6-point ABC-Bench treatment inserted), §4, §5, §6, §7, §12, §14, and the closing "Novel Engineering Implementation vs Novel Research Contribution" section — all updated to incorporate ABC-Bench. `docs/27-final-audit-output.md` (audit pass 2's summary) is not retroactively edited, since it accurately reported what was known/done at that time; this entry and the corresponding audit-pass-3 output document instead record the correction going forward.
- **Status:** decided.

### D-016: PROJECT_STATE.md as a local, untracked operational handoff file
- **Date:** audit pass 3
- **Context:** the existing documentation set (`docs/`, `README.md`, `AGENTS.md`) is comprehensive but entirely static/permanent — none of it is designed to answer "where does the project actually stand right now, today" for a developer or AI agent picking up work mid-implementation. Without such a file, each new session (human or AI) would need to infer current status by reading commit history, running tests, or guessing.
- **Options considered:** (a) add a "Current Status" section to `README.md`; (b) add a status section to `AGENTS.md`; (c) a dedicated, separate `PROJECT_STATE.md` file, explicitly local/untracked (chosen).
- **Reason for rejecting (a):** `README.md` is public-facing project description — mixing in fast-changing operational state (today's blockers, in-progress files) would make the README stale within days and confuse "what NEXUS is" with "what state it's in right now."
- **Reason for rejecting (b):** `AGENTS.md` is a stable ruleset for how agents should behave — it should reference PROJECT_STATE.md, not become it, for the same staleness reason as (a).
- **Decision:** (c) — a dedicated `PROJECT_STATE.md` at the project root, structured per the template in the governing audit prompt (current status, phase table, completed work, in-progress work, change log, decisions pointer, rejected approaches, testing status, known issues, blockers, next build target, do-not-change list, phase-completion checklist, handoff instructions, handoff history, final handoff note). Explicitly excluded from version control via `.gitignore` (verified via `git check-ignore`), since it is operational/session-local state, not permanent project documentation, and different developers/agents working from different branches or machines would otherwise produce merge conflicts on a file that's supposed to reflect "right now."
- **Tradeoffs:** the file can drift out of date if a developer/agent forgets to update it after a work session (mitigated by the explicit update rule in `PROJECT_STATE.md` §15 and the corresponding `AGENTS.md` instruction); being untracked also means it isn't automatically shared across machines/collaborators — accepted, since its purpose is single-session/single-machine operational continuity, not team-wide synchronized state (a team would need its own out-of-band handoff mechanism, out of scope here).
- **Consequences:** `PROJECT_STATE.md` (new file), `.gitignore` (new entry), `AGENTS.md` (new rules: read before modifying code, update after completing work, never commit it).
- **Status:** decided.
