# 02 — System Architecture

Cross-references: `04-software-architecture.md`, `13-state-machine-specification.md`, `12-agent-contracts.md`, `14-tool-execution-specification.md`, `24-docker-execution-specification.md`, `11-data-model.md`.

## 1. High-Level Architecture

```mermaid
flowchart TD
    U[User / Researcher] --> API[NEXUS API - FastAPI]
    API --> CTRL[NEXUS Controller]
    CTRL --> SM[State Machine]
    SM --> AGT[Specialized Agent]
    AGT --> TOOL[Tool Execution Layer]
    TOOL --> EVID[Evidence Collector]
    EVID --> EVAL[Transition Evaluator]
    EVAL --> SM
    CTRL --> DB[(PostgreSQL)]
    TOOL --> DOCKER[Docker Execution]
    TOOL --> GIT[Git Operations]
    AGT --> LLM[LLM Provider - Groq / abstracted]
    SM -->|RELEASE / benchmark scoring| IE[Independent Evaluator]
    IE --> HIDDEN[(Hidden Acceptance Tests)]
    IE --> DB
```

This mirrors the core architecture mandated in the source spec:

```
USER → NEXUS CONTROLLER → STATE MACHINE → SPECIALIZED AGENT →
TOOL EXECUTION → EVIDENCE → TRANSITION EVALUATOR → NEXT STATE
```

**Independent Evaluator (mandatory correction, see `19-research-and-novelty.md` and `15-benchmark-specification.md`):** NEXUS's own agents (Tester, Verifier) produce evidence used for *mission-internal* transition decisions (TEST, VERIFY), but this evidence is never sufficient on its own to certify **benchmark/research success**. For any mission run under a benchmark task (`benchmark_task_id` set), final scoring is performed by a separate Independent Evaluator component that runs hidden acceptance tests the agents never see — see §15 below and `15-benchmark-specification.md` §Independent Evaluation.

## 2. Component Architecture

```mermaid
flowchart LR
    subgraph API_Layer
        A1[Mission API]
        A2[Status API]
        A3[Benchmark API]
        A4[Metrics API]
    end
    subgraph Controller_Layer
        C1[Mission Controller]
        C2[Lifecycle Runner]
    end
    subgraph State_Machine
        S1[State Registry]
        S2[Transition Evaluator]
        S3[Entry/Exit Conditions]
    end
    subgraph Agent_Layer
        AG1[Planner]
        AG2[Coder]
        AG3[Tester]
        AG4[Debugger]
        AG5[Verifier]
    end
    subgraph Tool_Layer
        T1[Filesystem Tool]
        T2[Git Tool]
        T3[Shell/pytest Tool]
        T4[Docker Tool]
        T5[HTTP Tool]
    end
    subgraph Persistence
        P1[(missions)]
        P2[(mission_states)]
        P3[(agent_actions)]
        P4[(tool_calls)]
        P5[(events)]
    end

    API_Layer --> Controller_Layer --> State_Machine --> Agent_Layer --> Tool_Layer
    Tool_Layer --> Persistence
    State_Machine --> Persistence
    Agent_Layer --> Persistence
```

## 3. Agent Architecture

Each agent is invoked only by the Lifecycle Runner for its owning state(s). Agents do not call each other directly — see §6 (no uncontrolled agent-to-agent communication).

```mermaid
flowchart TD
    Runner[Lifecycle Runner] -->|PLAN state| Planner
    Runner -->|IMPLEMENT state| Coder
    Runner -->|TEST state| Tester
    Runner -->|DIAGNOSE, REPAIR state| Debugger
    Runner -->|VERIFY state| Verifier
    Planner --> Tools[(Permitted Tools)]
    Coder --> Tools
    Tester --> Tools
    Debugger --> Tools
    Verifier --> Tools
```

## 4. Lifecycle Architecture

See `13-state-machine-specification.md` for full detail. Summary of states:

`PLAN → IMPLEMENT → TEST → DEPLOY → OBSERVE → DIAGNOSE → REPAIR → VERIFY → RELEASE`, with `ROLLBACK`, `FAILED`, `CANCELLED` as exit states reachable from multiple points.

## 5. Data Flow

```mermaid
flowchart LR
    Mission[Mission Definition] --> State[Mission State]
    State --> Action[Agent Action]
    Action --> ToolCall[Tool Call]
    ToolCall --> Evidence[Execution Evidence]
    Evidence --> Gate[Transition Gate]
    Gate -->|pass| NextState[Next State]
    Gate -->|fail| Failure[Failure Record]
    Failure --> Recovery[Recovery Flow]
```

## 6. Mission Execution Flow

```mermaid
sequenceDiagram
    participant U as User
    participant API as API
    participant CTRL as Controller
    participant SM as State Machine
    participant AG as Agent
    participant T as Tool Layer

    U->>API: POST /missions
    API->>CTRL: create_mission()
    CTRL->>SM: enter PLAN
    SM->>AG: invoke Planner
    AG->>T: read repo / propose plan
    T-->>AG: evidence
    AG-->>SM: plan output + evidence
    SM->>SM: evaluate transition gate
    SM->>SM: enter IMPLEMENT
    Note over SM,AG: repeats for each state until RELEASE, ROLLBACK, FAILED, or CANCELLED
```

## 7. Failure/Recovery Flow

```mermaid
sequenceDiagram
    participant SM as State Machine
    participant Tester
    participant Debugger
    participant Verifier

    SM->>Tester: enter TEST
    Tester-->>SM: evidence: test failure
    SM->>SM: enter DIAGNOSE
    SM->>Debugger: invoke (diagnose)
    Debugger-->>SM: root-cause hypothesis
    SM->>SM: enter REPAIR
    SM->>Debugger: invoke (repair)
    Debugger-->>SM: patch + evidence
    SM->>SM: enter VERIFY
    SM->>Verifier: invoke
    Verifier-->>SM: pass/fail evidence
    alt verified
        SM->>SM: enter RELEASE
    else retry budget remaining
        SM->>SM: back to DIAGNOSE
    else retry budget exhausted
        SM->>SM: enter ROLLBACK or FAILED
    end
```

## 8. Repository Interaction

NEXUS interacts with the target repository exclusively through the Git tool (`14-tool-execution-specification.md`), never through raw filesystem mutation outside a tracked working tree. See `23-git-workflow.md`.

## 9. Docker Execution

All test execution, build steps, and deployment simulation run inside ephemeral, resource-limited containers. See `24-docker-execution-specification.md`.

## 10. Database Interaction

The Persistence layer records every mission, state transition, agent action, tool call, and piece of evidence. See `11-data-model.md`.

## 11. LLM Interaction

Agents call the LLM abstraction layer (`05-ai-specification.md`), never a provider SDK directly. Groq is the initial concrete provider.

## 12. Benchmark Execution Architecture

```mermaid
flowchart TD
    Suite[Benchmark Suite] --> TaskLoader[Task Loader]
    TaskLoader --> Runner[Mission Runner]
    Runner -->|Condition A, V2 only| Generalist[Generalist Agent Baseline]
    Runner -->|Condition B, V2 only| Loose[Loosely Coordinated Multi-Agent Baseline]
    Runner -->|Condition C, V1 and V2| Nexus[NEXUS]
    Generalist --> ModifiedRepo1[Modified Repository]
    Loose --> ModifiedRepo2[Modified Repository]
    Nexus --> ModifiedRepo3[Modified Repository]
    ModifiedRepo1 --> IE[Independent Evaluator]
    ModifiedRepo2 --> IE
    ModifiedRepo3 --> IE
    IE --> Hidden[(Hidden Acceptance Tests — never shown to agents)]
    IE --> GroundTruth[Ground-Truth Outcome]
    GroundTruth --> Results[(Trajectory + Evaluation Store)]
    Results --> Metrics[Evaluation Layer]
```

The Independent Evaluator sits between "modified repository" and "ground-truth outcome" for **every** condition, not only NEXUS — this keeps benchmark scoring identical across A/B/C, which is itself a control variable (see `16-experiment-design.md` §Controls Held Constant). Note the V1/V2 scope distinction on the Runner edges: V1 exercises Condition C (NEXUS) only, for engineering validation; Conditions A and B are built in Development Roadmap Phase 6 and exercised starting in V2 (Phase 7). See `15-benchmark-specification.md` §V1 vs V2 Scope and `20-development-roadmap.md` for the authoritative phasing — this diagram must not be read as implying A/B/C all run in V1.

## 13. Baseline Architecture

- **Condition A (Generalist), V2 only:** a single agent with full tool access and no phase separation, given the same mission and acceptance criteria.
- **Condition B (Loosely coordinated multi-agent), V2 only:** the same five roles (Planner/Coder/Tester/Debugger/Verifier) but coordinated via free-form message passing rather than an explicit state machine with evidence-gated transitions.
- **Condition C (NEXUS), V1 and V2:** the full phase-aware orchestrator.

See `16-experiment-design.md` for the full controlled comparison and `15-benchmark-specification.md` for the V1/V2 scope split.

## 14. Ablation Architecture

Corrected ablation set (supersedes the earlier three-item list; aligned with `20-development-roadmap.md` Phase 8 and `16-experiment-design.md` §Ablation Study):

| Ablation | Description | Essential for V2? |
|---|---|---|
| A — No explicit lifecycle state | Agents run the same five roles but the controller does not enforce the 12-state machine; agents self-report when to move to the next phase | Yes — isolates the state-machine variable directly |
| B — No structured recovery | DIAGNOSE/REPAIR/VERIFY cycle is replaced with a single-shot repair attempt (no budget, no repeated-hypothesis escalation) | Yes — isolates the recovery-structure variable, the metric most tied to the research question |
| C — No phase-specific specialization | A single generalist agent replaces the five specialized roles, but still runs inside the full NEXUS state machine | Yes — this is distinct from Condition A (which also lacks the state machine); isolates specialization from orchestration |
| D — No evidence-based transition gating | Transitions are accepted on the invoked agent's self-report ("I finished") rather than the Transition Evaluator's deterministic evidence check | Yes — directly tests the hallucination-handling design decision (`26-decision-log.md` D-010) |
| E — Full NEXUS | No ablation; the complete system as specified | Yes (control) |

**Which ablations are essential and why:** all five (A–E, including the full-system control E) are considered essential rather than optional, because each isolates exactly one of the four mechanisms named in the research contribution (`19-research-and-novelty.md` §5: phase-aware lifecycle, persistent state, evidence-based transitions, structured recovery) plus the specialization variable already covered by Condition B in the main experiment. Per source-spec guidance ("do not automatically require every ablation if sample size makes the study statistically weak"): if V2's sample size (50–100 missions) proves too small to run all five ablations with adequate statistical power per ablation, the priority order for cutting is D → C → A → B (drop evidence-gating and specialization ablations first, since Condition B in the main experiment already partially covers specialization, and D is the most expensive to isolate cleanly); B (recovery-structure) is dropped last, since it is most directly tied to the primary research question's emphasis on cross-phase failure recovery. This prioritization is itself an ASSUMPTION, to be revisited once V1 gives real cost/time data (see `20-development-roadmap.md` Phase 5 exit condition).
