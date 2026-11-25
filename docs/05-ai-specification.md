# 05 — AI Specification

Cross-references: `12-agent-contracts.md`, `13-state-machine-specification.md`, `08-security-specification.md`.

## 1. LLM Abstraction

All agent-LLM interaction goes through a single `LLMProvider` interface:

```python
class LLMProvider(Protocol):
    async def complete(self, request: LLMRequest) -> LLMResponse: ...
```

No agent or controller code imports a provider SDK directly. This is what makes the architecture provider-agnostic (product requirement NFR2).

## 2. Provider Interface

```python
@dataclass
class LLMRequest:
    messages: list[Message]
    tools: list[ToolSchema] | None
    response_schema: dict | None   # for structured output
    max_tokens: int
    temperature: float

@dataclass
class LLMResponse:
    content: str | None
    tool_calls: list[ToolCallRequest] | None
    structured_output: dict | None
    usage: TokenUsage
    raw_provider_response: dict     # retained for observability
```

## 3. Model Configuration

Initial provider: **Groq**. Model identifier, temperature, max tokens, and timeout are configuration values (see `21-configuration-specification.md`), not hardcoded — swapping models within Groq (or swapping providers entirely) requires no code change to agents.

OPEN QUESTION: exact Groq model choice (e.g. which Llama/Mixtral-class model currently offered) should be verified against current Groq documentation at implementation time rather than assumed from training data.

## 4. Prompt Architecture

Each agent has:
- A fixed **system prompt** defining its role, allowed tools, and required evidence (versioned — see `25-reproducibility-plan.md`)
- A **context block** assembled per-invocation from mission state, prior evidence, and relevant persisted history
- A **task instruction** specific to the current state

Prompts are stored as versioned templates (e.g. `app/agents/prompts/coder_v1.md`), not inlined as ad hoc strings, so prompt changes are tracked in the decision log / git history.

## 5. Context Management

- Each agent invocation receives only the context relevant to its phase and mission (not the entire mission history verbatim) — a summarized "mission digest" plus the most recent relevant evidence.
- Full history remains in persistence and is retrievable, but is not blindly appended to every prompt (token budget management).
- DECISION REQUIRED: exact summarization strategy (rule-based digest vs LLM-generated summary) — default proposed: rule-based digest for V1 (deterministic, cheaper, easier to reproduce), LLM summarization deferred as a V2 option.

## 6. Structured Output

Agents that must produce machine-readable output (Planner's plan, Verifier's pass/fail judgment) request structured output via the provider's JSON-schema/tool-calling mechanism where supported. If the provider does not reliably support structured output, NEXUS falls back to a strict prompt-plus-parser with schema validation and a bounded number of reformat retries (see §9).

## 7. Agent Contracts

Full formal contracts are defined in `12-agent-contracts.md`. Summary role list:

| Agent | Phase(s) | Core responsibility |
|---|---|---|
| Planner | PLAN | Produce an implementation plan with acceptance-mapped steps |
| Coder | IMPLEMENT | Modify/create code per the plan |
| Tester | TEST | Write/run tests, produce pass/fail evidence |
| Debugger | DIAGNOSE, REPAIR | Diagnose root cause, produce a repair patch |
| Verifier | VERIFY | Independently confirm the repair/mission meets acceptance criteria |

## 8. Agent Memory

Agents are stateless between invocations at the process level — all "memory" is explicit, persisted mission context passed back in on each call. This is a deliberate design choice supporting the research contribution (explicit state vs implicit agent memory, see `01-product-requirements.md` engineering principle #2).

## 9. Retry Policy

- LLM call failure (timeout, 5xx, malformed structured output): up to **3 retries** with exponential backoff (DECISION REQUIRED — default proposed: 3, 2s/4s/8s backoff), then the agent invocation is recorded as failed and surfaced to the state machine as a failure evidence record.
- Malformed structured output that fails schema validation: 1 reformat retry with the validation error appended to the prompt, then treated as a failure.

## 10. Token/Context Limits

Per-request `max_tokens` and context-window budget are configuration values per agent (some agents, e.g. Coder, plausibly need a larger context budget than Verifier). Exact numeric defaults are implementation-time tuning and are marked OPEN QUESTION pending real usage data.

## 11. Failure Handling

Every LLM call failure produces an `Evidence` record (see `11-data-model.md`) with the raw error, not just a log line — failures must be queryable, not only loggable (product requirement: every failure should produce evidence).

## 12. Hallucination Handling

The LLM is never the sole authority on whether a phase succeeded. Every agent's claim of success must be checked against deterministic evidence where one exists (test exit codes, diff presence, file existence) — this is enforced at the Transition Evaluator, not left to agent self-report (see `13-state-machine-specification.md` §"evidence-based transitions").

**Extension to benchmark contexts (audit addition):** deterministic-evidence-checking at the Transition Evaluator prevents an agent's *unverified claim* from driving a state transition, but it does not by itself prevent a subtler failure mode: an agent-authored test that is technically deterministic (a real exit code) but incompletely specified (doesn't actually cover the acceptance criteria) can still produce a false "success" evidence record. This is a hallucination-adjacent risk one level up — not the LLM lying about results, but the LLM's own test-writing being an unreliable check on the LLM's own implementation. TeamBench's empirical finding (49% false-approval rate under self-evaluation, see `19-research-and-novelty.md` §2) is evidence this risk is real even when every individual evidence-check is technically deterministic. This is why the Independent Evaluator (`15-benchmark-specification.md` §Independent Evaluation) exists as a layer above per-transition evidence-gating, not a replacement for it: per-transition gating prevents the LLM from lying about a single step; the Independent Evaluator prevents the whole agent-authored evidence chain from being circular.

## 13. Tool-Use Protocol

Agents request tool use by returning a structured `tool_call` (name + validated arguments) from the LLM response. The agent wrapper validates the call against that agent's **allowed tools** (from its contract) before dispatching to the Tool Layer — an agent cannot invoke a tool outside its contract even if the LLM "decides" to (see `08-security-specification.md` §"AI recommendation vs deterministic enforcement").

## 14. Agent Observability

Every agent invocation is recorded as an `AgentAction` with: input context digest, raw LLM request/response (or a redacted version if it contains secrets), tool calls issued, and evidence produced. See `22-observability-specification.md`.
