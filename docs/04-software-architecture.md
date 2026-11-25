# 04 — Software Architecture

Cross-references: `02-system-architecture.md`, `12-agent-contracts.md`, `13-state-machine-specification.md`, `14-tool-execution-specification.md`, `21-configuration-specification.md`.

## 1. Directory Structure

```
project/
├── app/
│   ├── api/              # FastAPI routers, request/response wiring
│   ├── agents/            # Planner, Coder, Tester, Debugger, Verifier
│   ├── controller/         # Mission controller, lifecycle runner
│   ├── state_machine/      # State registry, transitions, gates
│   ├── tools/               # Filesystem, Git, shell, Docker, HTTP tool implementations
│   ├── execution/           # Docker execution engine
│   ├── git/                 # Git workflow helpers
│   ├── evaluation/          # Metrics computation from trajectory events (pure functions, no execution)
│   ├── benchmark/           # Benchmark task loader & runner, baseline conditions (A/B), Independent Evaluator (hidden-test execution)
│   ├── persistence/         # SQLAlchemy models, repositories, migrations glue
│   ├── models/               # Pydantic/domain models shared across layers
│   ├── schemas/               # API request/response schemas
│   ├── config/                 # Settings, environment loading
│   └── observability/          # Structured logging, event emission, correlation IDs
├── tests/
│   ├── unit/ integration/ system/ security/ benchmark/
├── frontend/
├── docs/
├── scripts/
├── benchmarks/
├── docker/
├── migrations/
├── .env.example
├── AGENTS.md
├── README.md
├── pyproject.toml
├── uv.lock
└── .gitignore
```

This matches the directory structure mandated in the source specification (§33 of the source prompt), with `uv.lock` added per the reproducibility requirement (`25-reproducibility-plan.md`). One file intentionally does **not** appear in this tree: `PROJECT_STATE.md`, which exists at the project root once a development session has begun but is deliberately excluded from version control (`.gitignore`) — see `AGENTS.md` §"Project State Workflow" and `26-decision-log.md` D-016. It is real, on-disk, operationally important, and simply not part of the permanent, source-controlled structure this section documents.

## 2. Module Responsibilities

| Module | Responsibility |
|---|---|
| `api` | HTTP surface only; no business logic |
| `controller` | Orchestrates mission lifecycle; owns the run loop |
| `state_machine` | Defines states, valid transitions, entry/exit conditions |
| `agents` | LLM-backed reasoning per phase; produces proposals, not direct side effects |
| `tools` | The only components permitted to perform side effects (filesystem, git, shell, docker, http) |
| `execution` | Docker container lifecycle for isolated code execution |
| `git` | Git-specific workflow logic layered on the Git tool |
| `evaluation` | Pure functions: raw events (including `benchmark_evaluations`) → metrics; no execution, no Docker |
| `benchmark` | Task definitions, loading, running the three experimental conditions, and the Independent Evaluator (executes hidden acceptance tests in an isolated container — see `08-security-specification.md` §22) |
| `persistence` | Data access; no business logic |
| `models` / `schemas` | Data shape definitions, validated at boundaries |
| `config` | Centralized settings, env var loading, validation |
| `observability` | Structured logging and event emission with mission/correlation IDs |

## 3. Dependency Architecture

Dependencies point inward, clean-architecture style:

```mermaid
flowchart TD
    API --> Controller
    Controller --> StateMachine
    Controller --> Agents
    Agents --> Tools
    Agents --> LLMAbstraction[AI / LLM Abstraction]
    Tools --> Execution
    Tools --> Git
    Controller --> Persistence
    Evaluation --> Persistence
    Benchmark --> Controller
    Benchmark --> Execution
    Benchmark --> Persistence
    Evaluation -->|reads benchmark_evaluations rows only, never re-executes hidden tests| Persistence
```

`models`/`schemas`/`config`/`observability` are used across all layers and have no inbound dependency on business logic.

## 4. Service Architecture

NEXUS is a single deployable backend service (FastAPI) plus a frontend dashboard, backed by PostgreSQL and Docker. No microservice split in V1 — this matches the explicit non-goal of avoiding a large microservice architecture.

## 5. Domain Layer

Core domain concepts, defined as Pydantic models in `app/models/`: `Mission`, `MissionState`, `AgentAction`, `ToolCall`, `Evidence`, `Failure`, `Repair`, `Verification`, `Event`.

## 6. Controller Layer

`app/controller/` owns:
- `MissionController`: create/cancel/query missions
- `LifecycleRunner`: drives the state machine loop — invoke agent for current state, collect evidence, evaluate transition gate, persist, move to next state

## 7. Agent Layer

Each agent (`app/agents/planner.py`, `coder.py`, `tester.py`, `debugger.py`, `verifier.py`) implements a common `Agent` interface (see `12-agent-contracts.md`) with `run(context) -> AgentOutput`. Agents call tools through an injected, permission-scoped tool registry — they never import tool implementations directly.

## 8. Tool Layer

`app/tools/` implements each tool behind a common `Tool` interface: `filesystem`, `git`, `shell` (pytest execution), `docker`, `http`. Every tool call is logged as a `ToolCall` record before and after execution (see `14-tool-execution-specification.md`).

## 9. Execution Layer

`app/execution/` wraps the Docker SDK/CLI: container creation with resource limits, timeout enforcement, log/artifact capture, and cleanup (see `24-docker-execution-specification.md`).

## 10. Persistence Layer

`app/persistence/` uses SQLAlchemy models mapped to the schema in `11-data-model.md`, with a repository per aggregate (`MissionRepository`, `EventRepository`, etc.). No other layer issues raw SQL.

## 11. Evaluation Layer

`app/evaluation/` consumes only persisted events (never live agent state) to compute metrics, ensuring metrics are always reproducible from the event log (see `17-evaluation-metrics.md`).

**Distinction from the Independent Evaluator (audit addition):** `app/evaluation/` is a pure-computation module (raw events → metrics, no execution, no Docker) — it is not where hidden acceptance tests run. The Independent Evaluator component (which executes hidden tests inside its own Docker container and writes `benchmark_evaluations` rows — see `15-benchmark-specification.md` §Independent Evaluation, `08-security-specification.md` §22) belongs in `app/benchmark/` alongside the baseline-condition runners, since it is benchmark-scoring infrastructure with real side effects (container execution), not a metrics-computation function. `app/evaluation/` then consumes `benchmark_evaluations` rows the same way it consumes any other persisted table — as read-only input to metric formulas — never re-deriving or re-running the hidden tests itself.

## 12. API Layer

`app/api/` — FastAPI routers grouped by resource (missions, states, agents, tools, events, failures, recovery, verification, git, benchmark, experiments, metrics, health). See `07-api-specification.md`.

## 13. Configuration Layer

`app/config/` — a single `Settings` object (pydantic-settings) loaded from environment variables, validated at startup. See `21-configuration-specification.md`.

## 14. Logging Layer

`app/observability/` — structured JSON logging with `mission_id`/`correlation_id` on every log line; also responsible for emitting `Event` records to persistence. See `22-observability-specification.md`.

## 15. Error Handling

- Tool-level errors are caught at the tool boundary and converted into `Evidence`/`Failure` records rather than raw exceptions propagating to the controller.
- Agent-level errors (LLM failure, malformed output) are caught in the agent wrapper and reported as a structured failure to the state machine.
- Unhandled exceptions at the controller level transition the mission to `FAILED` with the exception captured as evidence — they never crash the API process for other missions.

## 16. Async/Sync Strategy

FastAPI endpoints are async. The `LifecycleRunner` runs mission execution as a background async task (or a worker process — DECISION REQUIRED, default: in-process `asyncio` background task for V1, given single-machine scope; revisit if concurrency needs grow). Tool calls that wrap blocking operations (subprocess, Docker SDK) run via `asyncio.to_thread` or an async Docker client.

## 17. Dependency Injection

A lightweight DI approach: the `LifecycleRunner` and agents receive their tool registry, LLM client, and repositories via constructor injection, wired once at application startup. No heavyweight DI framework — this matches the "do not over-engineer" instruction (source spec §8).

## 18. Interface Definitions

Core interfaces (abstract base classes / Protocols):
- `Agent`: `run(context: AgentContext) -> AgentOutput`
- `Tool`: `execute(input: ToolInput) -> ToolOutput`
- `LLMProvider`: `complete(request: LLMRequest) -> LLMResponse`
- `StateHandler`: `enter(mission) -> None`, `evaluate_transition(evidence) -> TransitionResult`

## 19. Design Patterns

- Strategy pattern for `LLMProvider` implementations (provider-agnostic, see `05-ai-specification.md`)
- State pattern for the lifecycle state machine
- Repository pattern for persistence
- Command-style `ToolCall` records for auditability

## 20. Testing Boundaries

- Unit tests: pure logic (state transition rules, metric formulas, schema validation) with all I/O mocked
- Integration tests: real PostgreSQL (test DB), mocked LLM, real tool execution against a scratch repo
- System tests: full mission run against a real Docker environment with a mocked or real LLM (configurable)
See `09-testing-plan.md` for full detail.
