# 12 — Agent Contracts

Cross-references: `05-ai-specification.md`, `13-state-machine-specification.md`, `14-tool-execution-specification.md`, `08-security-specification.md`.

All contracts follow a common shape. Schemas are illustrative JSON Schema; exact field sets may be refined during implementation but must stay consistent with `11-data-model.md`'s `agent_actions.output` usage.

## Common Agent Interface

```python
class Agent(Protocol):
    name: str
    allowed_tools: list[str]
    prohibited_tools: list[str]

    async def run(self, context: AgentContext) -> AgentOutput: ...
```

```python
@dataclass
class AgentContext:
    mission_id: str
    state_name: str
    mission_digest: dict          # summarized history, see 05-ai-specification.md §5
    prior_evidence: list[Evidence]
    acceptance_criteria: list[str]

@dataclass
class AgentOutput:
    summary: str
    structured_result: dict        # schema varies per agent, see below
    tool_calls_requested: list[ToolCallRequest]
    evidence: list[Evidence]
```

---

## Planner

- **Input schema:** `AgentContext` with `state_name="PLAN"`; mission spec (from-scratch) or repo digest sourced from `mission.repository_source` (existing-repo — see `07-api-specification.md` for the `local_path`/`git_url` structure) plus `acceptance_criteria`.
- **Output schema:**
```json
{
  "plan_steps": [{"id": "string", "description": "string", "maps_to_criteria": ["string"]}],
  "risk_notes": ["string"]
}
```
- **Allowed tools:** `filesystem` (read-only), `git` (read-only: log, diff, show).
- **Prohibited tools:** `shell`, `docker`, any write-capable filesystem/git action.
- **Expected evidence:** repository structure digest (existing-repo mode) or confirmation of created project skeleton (from-scratch mode, deferred to IMPLEMENT for actual file creation — DECISION REQUIRED: Planner proposes structure, Coder creates it, keeping Planner read-only).
- **Failure behavior:** if no plan can be produced (e.g. acceptance criteria unsatisfiable given repo state), returns a structured "unplannable" result; state machine routes mission to `FAILED` with this evidence.
- **Timeout/retry:** standard LLM retry policy (`05-ai-specification.md` §9); no tool-call retries needed (read-only, low risk of transient tool failure beyond LLM retry).
- **Context requirements:** repo digest must be pre-computed by the controller before invocation (Planner does not crawl the whole repo itself in one giant call — bounded by a repository-inspection tool call limit, exact limit an OPEN QUESTION).

## Coder

- **Input schema:** `AgentContext` with `state_name="IMPLEMENT"`, the Planner's `plan_steps`.
- **Output schema:**
```json
{
  "changes_summary": "string",
  "files_touched": ["string"],
  "commit_message": "string"
}
```
- **Allowed tools:** `filesystem` (read/write), `git` (read, commit — not push/force-push).
- **Prohibited tools:** `shell` execution beyond what's needed for scaffolding (DECISION REQUIRED: Coder may invoke package-manager init commands, e.g. `npm init`, from an allowlist; general shell remains prohibited), `docker`.
- **Expected evidence:** a Git diff/commit produced; files touched match (a superset check, not exact-match) declared plan steps.
- **Failure behavior:** if the Coder cannot produce a valid patch (e.g. tool call rejected, malformed output after retries), the invocation is recorded as failed evidence and the state machine does not advance to `TEST`.
- **Timeout/retry:** standard LLM retry; tool-call level retry only for transient filesystem errors, not for rejected/invalid calls.
- **Context requirements:** needs the Planner's full `plan_steps`, not just a summary.

## Tester

- **Input schema:** `AgentContext` with `state_name="TEST"`, `files_touched` from Coder.
- **Output schema:**
```json
{
  "tests_written_or_used": ["string"],
  "test_command": "string"
}
```
- **Allowed tools:** `filesystem` (read/write for test files), `shell` (pytest execution only, via Docker — see `14-tool-execution-specification.md`), `git` (read).
- **Prohibited tools:** arbitrary shell, `docker` container lifecycle management directly (the Tester requests execution; the Execution layer manages the container).
- **Expected evidence:** a `test_results` record (`11-data-model.md`) with `passed_count`/`failed_count` populated from actual pytest exit data, never from the agent's self-report of "tests pass."
- **Failure behavior:** any failed test produces a `Failure` record classified `test` and routes the mission to `DIAGNOSE`.
- **Timeout/retry:** test execution timeout enforced by the Execution layer (`24-docker-execution-specification.md`), not the agent.
- **Context requirements:** needs the actual diff/files touched, not just Coder's summary, to write relevant tests.

## Debugger

- **Input schema:** `AgentContext` with `state_name` in `{"DIAGNOSE", "REPAIR"}`; the triggering `Failure` record.
- **Output schema (DIAGNOSE):**
```json
{ "root_cause_hypothesis": "string", "confidence": "low|medium|high", "evidence_used": ["string"] }
```
- **Output schema (REPAIR):**
```json
{ "patch_summary": "string", "commit_message": "string" }
```
- **Allowed tools:** `filesystem` (read/write), `git` (read, commit), `shell` (pytest re-run, via Docker), read access to prior `Evidence`/`Failure` records.
- **Prohibited tools:** none beyond the general prohibitions (no raw shell, no direct Docker lifecycle control, no force-push).
- **Expected evidence:** for REPAIR, a new commit and evidence that the originally failing test(s) were re-run.
- **Failure behavior:** if REPAIR does not resolve the originating failure within the configured retry budget (`18-failure-recovery-specification.md`), the mission routes to `ROLLBACK` or `FAILED` per that spec.
- **Timeout/retry:** bounded by the recovery spec's max-attempts, not by a separate agent-level retry count (the two are related but distinct — LLM-call retries are transient-error handling; recovery-attempt retries are mission-logic).
- **Context requirements:** full failure evidence, prior repair attempts (if any) and why they failed, so it does not repeat a known-bad patch.

## Verifier

- **Input schema:** `AgentContext` with `state_name="VERIFY"`; the mission's `acceptance_criteria`, the latest test results, and (if applicable) the repair being verified.
- **Output schema:**
```json
{ "passed": true, "evidence_reviewed": ["string"], "notes": "string" }
```
- **Allowed tools:** `filesystem` (read-only), `git` (read-only), `shell` (re-run the **agent-visible** test suite — i.e. tests the Tester or Debugger authored or the mission's own acceptance-criteria checks — via Docker; independent re-execution, not trusting the Tester's/Debugger's last run).
- **Prohibited tools:** any write-capable tool. The Verifier must not be able to "fix" anything itself — that would collapse the separation between implementation and independent verification.
- **Expected evidence:** an independently obtained test-suite result plus explicit acceptance-criteria mapping.
- **Failure behavior:** a `passed: false` result routes back to `DIAGNOSE` (if retry budget remains) or to `ROLLBACK`/`FAILED`.
- **Timeout/retry:** standard LLM retry for the judgment call; the underlying test re-run is subject to Docker execution timeout.
- **Context requirements:** must receive the full acceptance criteria list, not a paraphrase, to avoid criteria drift.

**Important scope correction (audit correction, see `26-decision-log.md` D-014):** the Verifier's `passed: true` is a necessary condition for `RELEASE` within a single mission's own lifecycle, but it is **not** sufficient to certify benchmark/research success. The Verifier re-runs tests that are ultimately traceable to NEXUS's own agents (Tester wrote them, or Debugger's repair targeted them) — this is a form of self-evaluation and must not be conflated with independent, external correctness certification. For any mission run under a benchmark task, the authoritative pass/fail is the separate Independent Evaluator's result against hidden acceptance tests the Verifier (and every other agent) never sees — see `15-benchmark-specification.md` §Independent Evaluation and `11-data-model.md`'s `benchmark_evaluations` table. Outside a benchmark context (an ad hoc, non-benchmark mission), the Verifier's judgment is the only evidence available and is used as-is; this limitation is disclosed, not hidden.

## Cross-Cutting Rules

- No agent has tools that let it directly transition mission state — state transitions are always decided by the Transition Evaluator based on evidence, never invoked by an agent.
- No agent-to-agent direct communication; all context passes through the controller/state machine.
- Every agent's LLM call and every tool call it makes is persisted (see `11-data-model.md`, `22-observability-specification.md`).
- **No agent — including the Verifier — ever receives `benchmark_tasks.hidden_acceptance_tests` in its context, prompt, or tool results, under any circumstances.** This is enforced structurally (see `11-data-model.md` §benchmark_tasks Access control, `08-security-specification.md` §"Hidden Evaluator Isolation"), not by prompt instruction alone. Agents are also never told a hidden evaluation exists for a given mission, to avoid the agent tailoring behavior toward "looking correct to an evaluator" rather than being correct — this mirrors the finding in TeamBench (Kim et al., 2026, see `19-research-and-novelty.md`) that self/prompt-only evaluation lets a verifier role approve a large fraction of objectively failing submissions.
