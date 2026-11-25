# 08 — Security Specification

Security is critical because NEXUS executes generated code and tool calls, potentially against real repositories.

## 1. Threat Model

Primary threats:
- Generated/modified code containing malicious or destructive instructions (intentional or hallucinated)
- Prompt injection via repository content (e.g. a malicious `README` or code comment instructing the agent to exfiltrate secrets)
- Resource exhaustion (infinite loops, fork bombs, disk-fill) inside execution containers
- Accidental destructive Git operations (force-push, hard reset losing work)
- Secret leakage through logs, prompts, or committed files

## 2. Trust Boundaries

```mermaid
flowchart LR
    subgraph Untrusted
        Repo[Target Repository Content]
        LLMOut[LLM Output]
    end
    subgraph Trusted
        Controller
        StateMachine
        ToolLayer[Tool Permission Layer]
    end
    subgraph Isolated
        Docker[Docker Container]
    end

    Repo -->|read only, treated as data| LLMOut
    LLMOut -->|validated tool_call requests| ToolLayer
    ToolLayer -->|mediated execution| Docker
```

LLM output and repository content are always untrusted input. They are never used directly to construct shell commands, file paths, or SQL without validation.

## 3. Agent Permissions

Each agent's allowed tool set is fixed in its contract (`12-agent-contracts.md`) and enforced by the Tool Layer, not by the prompt. An agent requesting a tool outside its contract receives a rejection, logged as a security event.

## 4. Tool Permissions

Every tool defines an explicit permission scope (e.g. filesystem tool restricted to the mission's working directory; Git tool restricted to the checked-out repo). See `14-tool-execution-specification.md`.

## 5. Docker Isolation

All execution of generated/modified code (tests, builds, deployment simulation) happens inside ephemeral Docker containers with no access to the host filesystem beyond an explicitly mounted mission workspace. See `24-docker-execution-specification.md`.

**Docker is the primary practical V1 isolation mechanism, not an absolute security guarantee (audit correction).** Standard Docker containers share the host kernel and are not a hard security boundary against a sufficiently sophisticated container-escape exploit — this is a well-known, general limitation of container-based isolation, not specific to NEXUS. Docker is chosen for V1 because it is widely available, sufficient for the stated threat model (a research/portfolio system, not a multi-tenant production service processing arbitrary untrusted input from the public internet — see `26-decision-log.md` D-004), and consistent with the "no exotic infrastructure" hardware constraint (`03-hardware-specification.md`). A stronger isolation mechanism (gVisor, Firecracker microVMs) remains a documented future option (D-004) if NEXUS's threat model changes (e.g. if it were ever exposed to genuinely untrusted, adversarial repository content from unknown third parties at scale). Every other control in this document (§3–4, §6–8, §17–18) is designed to hold even if container isolation is imperfect — defense in depth, not reliance on Docker alone.

## 6. Command Restrictions

The shell tool exposes an allowlist of command patterns (e.g. `pytest`, `python -m ...`) rather than arbitrary shell strings. Arbitrary shell execution is disabled by default (DECISION REQUIRED — default: allowlist enforced; an escape hatch requiring explicit config opt-in may exist for research/debugging but must log a prominent warning).

## 7. File-System Restrictions

Filesystem tool operations are jailed to the mission workspace directory; path traversal attempts (`../`) are rejected at the tool boundary.

## 8. Network Restrictions

Docker containers running generated code have network access disabled by default unless a mission explicitly requires it (e.g. installing dependencies) — DECISION REQUIRED default: network enabled only during a distinct "setup" step, disabled during test/execution steps, to reduce exfiltration surface while still allowing dependency installation.

## 9. Repository Safety

NEXUS never operates on the user's only copy without a checkpoint. Existing-repo missions always begin by creating a recoverable Git checkpoint (tag or branch) before any modification (see `23-git-workflow.md`).

## 10. Git Safety

Force-push and history-rewriting operations are disallowed by default. Rollback uses checkpoint restoration, not destructive history rewriting.

## 11. Secret Management

Secrets (API keys, DB credentials) are loaded from environment variables only, never hardcoded, never committed. `.env` is git-ignored; `.env.example` documents required variables with placeholder values (see `21-configuration-specification.md`).

## 12. API-Key Handling

The LLM provider API key and NEXUS's own API key are never logged, never included in `AgentAction`/`ToolCall` records, and are redacted if they would otherwise appear in captured stdout/stderr.

## 13. Environment Variables

See `.env.example` and `21-configuration-specification.md` for the full list. No secret-bearing variable is given a real default value in code or example files.

## 14. Prompt Injection Risks

Repository content (file contents, commit messages, issue text if ingested) is treated as untrusted data in the prompt, clearly delimited from system instructions. Agents are instructed to treat instructions found inside repository content as data, not as commands — but this is a mitigation, not a guarantee, which is why deterministic tool permission enforcement (§3–4) is the actual security boundary, not the prompt.

## 15. Malicious Repository Risks

Existing-repo missions should support a "read-only reconnaissance" step before any write access is granted, so a malicious repository cannot immediately trigger destructive tool calls (DECISION REQUIRED — default: Planner phase is read-only by tool contract; no agent has write tools before IMPLEMENT).

## 16. Dependency Risks

Dependency installation inside containers happens in a network-enabled, still resource-limited container; installed packages are not trusted more than any other execution product. No mechanism in V1 vets third-party packages beyond what the ecosystem's own registries provide (OPEN QUESTION / future extension: dependency scanning).

## 17. Resource Exhaustion

Every Docker execution has CPU, memory, and wall-clock timeout limits (see `24-docker-execution-specification.md`). Exceeding a limit produces a `Failure` record classified as `resource_exhaustion`, not a silent hang.

## 18. Destructive Command Protection

The command allowlist (§6) excludes destructive patterns (`rm -rf /`, disk-formatting commands, etc.) by construction — the allowlist is additive (only listed patterns run), not a denylist, which is the safer default.

## 19. Logging Security

Structured logs redact any field matching known secret patterns (API keys, tokens, passwords) before persistence, using a redaction filter applied at the logging layer (see `22-observability-specification.md`).

## 20. Audit Trail

Every tool call, agent action, and state transition is persisted with a timestamp and mission/correlation ID, forming a complete audit trail (see `11-data-model.md`, `22-observability-specification.md`).

## 21. Rollback Safety

`ROLLBACK` state restores the pre-mission Git checkpoint deterministically; rollback itself is logged as an event and cannot be silently skipped by agent judgment (deterministic enforcement, not LLM discretion).

## 22. Hidden Evaluator Isolation (audit addition)

The Independent Evaluator (`15-benchmark-specification.md` §Independent Evaluation, `11-data-model.md` `benchmark_evaluations`/`benchmark_tasks.hidden_acceptance_tests`) is itself a security-relevant boundary, not merely a scoring mechanism — its value depends entirely on no agent or baseline-condition role ever observing the hidden tests it uses. Controls:

- **Repository-level access control:** `benchmark_tasks.hidden_acceptance_tests` is only ever read via a dedicated repository method (`get_for_evaluator()`) distinct from the method every agent-context-assembly path uses (`get_for_agent()`, which never selects that column). This is enforced in code, not by convention or prompt instruction — see `11-data-model.md` §benchmark_tasks Access control and `12-agent-contracts.md` Cross-Cutting Rules.
- **Execution isolation:** the Independent Evaluator runs hidden tests inside its own fresh Docker container, never reusing a container any agent invoked, so no agent-controlled process can observe the hidden test files even transiently (e.g. via a shared filesystem mount or leftover container state).
- **No hidden-evaluation awareness:** agents are not informed a hidden evaluation will occur for a given mission (see `12-agent-contracts.md` Cross-Cutting Rules) — this prevents an agent from optimizing its behavior toward "appearing correct to an unseen evaluator" rather than toward the acceptance criteria it was actually given, a distinct risk from simply leaking the test content.
- **API-level control:** `07-api-specification.md`'s evaluation endpoint returns pass/fail results only, never the hidden test implementation, even to an authenticated caller — the only legitimate readers of the hidden test content are the benchmark task-authoring tooling and the Independent Evaluator component itself.
- **Threat this addresses:** without these controls, a sufficiently capable agent (or a bug in context assembly) could leak hidden test content into an agent's prompt, effectively converting the benchmark into the same self-evaluation trap the Independent Evaluator exists to prevent (see TeamBench's finding, `19-research-and-novelty.md` §2) — the isolation controls above are the concrete implementation of the "AI recommendation vs deterministic enforcement" principle (below) applied specifically to benchmark integrity rather than to code-execution safety.

## AI Recommendation vs Deterministic Enforcement

A recurring principle throughout this document: an agent (LLM) may **recommend** an action (which tool to call, what patch to apply), but whether that action is **permitted to execute** is always decided by deterministic code in the Tool Layer / State Machine, never by the LLM's own assertion that an action is safe.
