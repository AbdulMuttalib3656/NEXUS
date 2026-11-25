# AGENTS.md — Instructions for AI Coding Agents Working on This Repository

This file governs any AI coding agent (including NEXUS's own agents during development, or an external coding assistant used to build NEXUS) that modifies this repository.

## Project State Workflow (read this first)

Before starting any work, in this order:
1. Read `PROJECT_STATE.md` if it exists at the project root. It tells you the current phase, what's completed, what's in progress, current blockers, and the exact next task — this is the fastest way to know where the project actually stands, faster than inferring it from `git log` or re-reading all of `docs/`.
2. Read this file (`AGENTS.md`) in full.
3. Read the specific architecture document(s) relevant to the current phase, as pointed to by `PROJECT_STATE.md` §11 "Next Build Target."
4. Identify the current phase and the exact next task from `PROJECT_STATE.md` §1/§2/§11.
5. Implement only the authorized phase/task — **never implement a future phase**, even if it looks like an obvious next step, unless `PROJECT_STATE.md` explicitly authorizes it (see its §13 Phase Completion Checklist — a phase is only authorized once its checklist is satisfied and a human has signed off).
6. Run the required tests for whatever you changed (`docs/09-testing-plan.md`).
7. Update `PROJECT_STATE.md` after completing any meaningful work: current phase status, completed work, files modified, test results, issues found, decisions made, and the next task. Do this every session — do not defer it, and do not mark a phase COMPLETE merely because code was written (see `PROJECT_STATE.md` §15's update rule and §13's checklist).

`PROJECT_STATE.md` is **local and must never be committed to Git.** It is already listed in `.gitignore`. Never run `git add PROJECT_STATE.md` or otherwise force it into a commit — verify with `git status`/`git check-ignore -v PROJECT_STATE.md` if unsure. If `PROJECT_STATE.md` does not exist (e.g. a fresh clone that didn't preserve it, since it's untracked), that is expected — recreate it from the template embedded in this project's audit history (`docs/26-decision-log.md` D-016) or ask a human for the current state before proceeding; do not silently assume Phase 0 or guess at project status.

## General Rules

- Read the relevant documentation in `docs/` before modifying code. Every module maps to a specific spec document (see `docs/04-software-architecture.md` §2).
- Follow the architecture documents. Do not invent requirements not present in `docs/01-product-requirements.md` or its cross-referenced documents.
- Do not silently change architecture. If a design decision needs to change, update the relevant `docs/` file(s) and add an entry to `docs/26-decision-log.md` in the same change.
- Never skip phases and never implement a future phase ahead of the one `PROJECT_STATE.md` currently authorizes — see "Project State Workflow" above.
- Do not remove tests to make them pass.
- Do not weaken security controls (`docs/08-security-specification.md`) to make a feature easier to implement.
- Do not bypass the state machine (`docs/13-state-machine-specification.md`) — no direct mission-status mutation outside the Transition Evaluator.
- Do not bypass tool permissions (`docs/14-tool-execution-specification.md`) — no agent gains a tool outside its contract (`docs/12-agent-contracts.md`).
- Do not expose secrets. Never print, log, or commit `.env` contents or API keys.
- Do not commit `.env` files.
- Do not fabricate benchmark results. A metrics report with no underlying run data is invalid — see `docs/17-evaluation-metrics.md`.
- Never claim completion without evidence — a phase, task, or feature is "done" only when its documented acceptance criteria (`docs/20-development-roadmap.md`, `PROJECT_STATE.md` §11/§13) are actually verified, not merely attempted.
- Do not fabricate research results. No claim in `docs/19-research-and-novelty.md` or a paper/report derived from it should state a result that hasn't actually been produced by `docs/16-experiment-design.md`'s experiment. This includes not asserting a related work does or doesn't exist without actually verifying it — see `docs/26-decision-log.md` D-015 for an example of this exact failure mode occurring and being corrected.
- **Never modify, read into agent context, or expose hidden benchmark tests.** `benchmark_tasks.hidden_acceptance_tests` (`docs/11-data-model.md`) exists specifically so no agent — including code an AI coding agent writes to implement an agent — can see or influence it. This applies to implementation work too: do not add a code path that lets `app/agents/` or `app/benchmark/` baseline-condition code read that column, even for debugging convenience. See `docs/08-security-specification.md` §22 "Hidden Evaluator Isolation."
- Never bypass hidden evaluation and never modify benchmark scoring logic to make a run "pass" — if a mission fails the Independent Evaluator, that is a valid, reportable result (see `docs/17-evaluation-metrics.md` §"False-Release Rate"), not a bug to route around.
- Never add `PROJECT_STATE.md` to Git — see "Project State Workflow" above.

## Architecture Rules

- Core orchestration remains explicit and inspectable — no hidden control flow inside an agent's prompt that the state machine can't see.
- State transitions must be deterministic where `docs/13-state-machine-specification.md` specifies determinism. Where a transition is LLM-assisted, the LLM's output must be treated as evidence input to deterministic transition logic, not as the transition decision itself.
- Agents operate through their defined contracts (`docs/12-agent-contracts.md`) only.
- Tools are permission-controlled per `docs/14-tool-execution-specification.md` and `docs/08-security-specification.md`.
- LLM output is never the sole enforcement mechanism for a security-relevant decision.

## Testing Rules

- Every meaningful implementation change must include appropriate tests, per `docs/09-testing-plan.md` — run the relevant test category (unit/integration/system/security/benchmark) for whatever layer changed before considering work done.
- Never disable failing tests merely to achieve green CI. If a test seems wrong, fix or replace it deliberately, with a note in the PR/commit explaining why — don't silently skip it.

## Git Rules

- Preserve recoverable commits. Do not squash or rewrite history in ways that lose the record of what was tried.
- Never force-reset user work without explicit authorization.
- Never delete benchmark data (`benchmarks/`, or persisted trajectory data) without explicit authorization.
- Never rewrite experiment history silently — if a past experiment's data needs correction, document why in `docs/26-decision-log.md`.

## Security Rules

- Never execute untrusted commands directly on the host. All execution of generated/modified code goes through Docker (`docs/24-docker-execution-specification.md`).
- Never expose API keys in code, logs, commits, or test fixtures.
- Validate tool arguments at the tool boundary (`docs/14-tool-execution-specification.md`) — never trust an LLM-provided argument as pre-validated.
- Enforce resource limits (CPU, memory, timeout) on every execution container.

## When Uncertain

If a requirement is ambiguous or a design decision is genuinely open, mark it `DECISION REQUIRED`, `ASSUMPTION`, or `OPEN QUESTION` in the relevant doc — consistent with the conventions already used throughout `docs/` — rather than guessing silently and moving on.
