# 11 — Data Model

Cross-references: `07-api-specification.md` (schemas must match), `22-observability-specification.md`.

## ER Diagram

```mermaid
erDiagram
    MISSIONS ||--o{ MISSION_STATES : has
    MISSIONS ||--o{ AGENT_ACTIONS : has
    MISSIONS ||--o{ TOOL_CALLS : has
    MISSIONS ||--o{ FAILURES : has
    MISSIONS ||--o{ REPAIRS : has
    MISSIONS ||--o{ VERIFICATIONS : has
    MISSIONS ||--o{ GIT_OPERATIONS : has
    MISSIONS ||--o{ TEST_RESULTS : has
    MISSIONS ||--o{ DEPLOYMENTS : has
    MISSIONS ||--o{ EVENTS : has
    MISSIONS ||--o| BENCHMARK_EVALUATIONS : scored_by
    MISSIONS }o--|| BENCHMARK_TASKS : instantiates
    EXPERIMENTS ||--o{ MISSIONS : runs
    FAILURES ||--o{ REPAIRS : triggers
    REPAIRS ||--o{ VERIFICATIONS : validated_by
    AGENT_ACTIONS ||--o{ TOOL_CALLS : issues
    BENCHMARK_TASKS ||--o| BENCHMARK_TASKS : has_hidden_tests

    MISSIONS {
        uuid id PK
        string title
        string mode
        string repository_source_type
        string repository_source_path
        string repository_source_url
        string status
        string current_state
        uuid experiment_id FK
        uuid benchmark_task_id FK
        timestamp created_at
        timestamp updated_at
    }
    MISSION_STATES {
        uuid id PK
        uuid mission_id FK
        string state_name
        timestamp entered_at
        timestamp exited_at
        string exit_reason
    }
    AGENT_ACTIONS {
        uuid id PK
        uuid mission_id FK
        string agent_name
        string state_name
        jsonb input_digest
        jsonb output
        timestamp created_at
    }
    TOOL_CALLS {
        uuid id PK
        uuid agent_action_id FK
        uuid mission_id FK
        string tool_name
        jsonb arguments_redacted
        jsonb result
        string status
        integer duration_ms
        timestamp created_at
    }
    FAILURES {
        uuid id PK
        uuid mission_id FK
        string classification
        string originating_state
        jsonb evidence
        timestamp created_at
    }
    REPAIRS {
        uuid id PK
        uuid failure_id FK
        uuid mission_id FK
        integer attempt_number
        jsonb patch_summary
        string outcome
        timestamp created_at
    }
    VERIFICATIONS {
        uuid id PK
        uuid mission_id FK
        uuid repair_id FK
        boolean passed
        jsonb evidence
        timestamp created_at
    }
    GIT_OPERATIONS {
        uuid id PK
        uuid mission_id FK
        string operation_type
        string commit_sha
        text diff_summary
        timestamp created_at
    }
    TEST_RESULTS {
        uuid id PK
        uuid mission_id FK
        integer passed_count
        integer failed_count
        jsonb details
        timestamp created_at
    }
    DEPLOYMENTS {
        uuid id PK
        uuid mission_id FK
        string status
        jsonb evidence
        timestamp created_at
    }
    EVENTS {
        uuid id PK
        uuid mission_id FK
        string event_type
        jsonb payload
        string correlation_id
        timestamp created_at
    }
    EXPERIMENTS {
        uuid id PK
        string name
        string condition
        jsonb config
        timestamp created_at
    }
    BENCHMARK_TASKS {
        uuid id PK
        string name
        string category
        integer complexity_level
        jsonb definition
        jsonb hidden_acceptance_tests
        timestamp created_at
    }
    BENCHMARK_EVALUATIONS {
        uuid id PK
        uuid mission_id FK
        uuid benchmark_task_id FK
        boolean passed
        jsonb hidden_test_results
        string ground_truth_outcome
        boolean matched_ground_truth
        timestamp created_at
    }
```

## Table Definitions

### missions
- **Purpose:** root aggregate for a single mission run.
- **Fields:** `id` (PK), `title`, `mode` (`existing_repo`|`from_scratch`), `repository_source_type` (`local_path`|`git_url`|null — null only when `mode == "from_scratch"`), `repository_source_path` (nullable), `repository_source_url` (nullable — exactly one of `repository_source_path`/`repository_source_url` is set when `mode == "existing_repo"`, matching `07-api-specification.md`'s `repository_source` request shape), `status`, `current_state`, `experiment_id` (FK, nullable — null for ad hoc missions), `benchmark_task_id` (FK, nullable), `created_at`, `updated_at`.
- **Indexes:** `status`, `experiment_id`.
- **Constraints:** `repository_source_type = 'local_path'` implies `repository_source_path IS NOT NULL AND repository_source_url IS NULL`; `repository_source_type = 'git_url'` implies the reverse. Enforced at the application layer (schema validation) and, where the database supports it, a `CHECK` constraint.
- **Lifecycle:** created on mission start, updated on every state transition, terminal on `RELEASE`/`ROLLBACK`/`FAILED`/`CANCELLED`.
- **Retention:** retained indefinitely in V1 (research data); no automatic deletion.

### mission_states
- **Purpose:** ordered record of every state the mission entered.
- **Fields:** `id`, `mission_id` (FK), `state_name`, `entered_at`, `exited_at`, `exit_reason`.
- **Indexes:** `mission_id, entered_at`.
- **Constraints:** `state_name` must be one of the 12 defined states.

### agent_actions
- **Purpose:** record of each agent invocation.
- **Fields:** `id`, `mission_id` (FK), `agent_name`, `state_name`, `input_digest` (jsonb), `output` (jsonb), `created_at`.
- **Indexes:** `mission_id, created_at`.

### tool_calls
- **Purpose:** record of every tool invocation, mediated and logged.
- **Fields:** `id`, `agent_action_id` (FK, nullable — some tool calls are controller-initiated, e.g. checkpointing), `mission_id` (FK), `tool_name`, `arguments_redacted` (jsonb, secrets stripped), `result` (jsonb), `status`, `duration_ms`, `created_at`.
- **Indexes:** `mission_id, created_at`, `tool_name`.

### failures
- **Purpose:** classified failure records.
- **Fields:** `id`, `mission_id` (FK), `classification` (`implementation`|`test`|`deployment`, extensible), `originating_state`, `evidence` (jsonb), `created_at`.
- **Indexes:** `mission_id`, `classification`.

### repairs
- **Purpose:** repair attempts tied to a failure.
- **Fields:** `id`, `failure_id` (FK), `mission_id` (FK), `attempt_number`, `patch_summary` (jsonb), `outcome` (`verified`|`failed`|`abandoned`), `created_at`.
- **Constraints:** `attempt_number` bounded by configured max retries (see `18-failure-recovery-specification.md`).

### verifications
- **Purpose:** Verifier agent's independent judgment.
- **Fields:** `id`, `mission_id` (FK), `repair_id` (FK, nullable — a mission can be verified without a prior repair, e.g. first-pass success), `passed` (bool), `evidence` (jsonb), `created_at`.

### git_operations
- **Purpose:** record of Git actions taken during the mission.
- **Fields:** `id`, `mission_id` (FK), `operation_type` (`checkpoint`|`commit`|`rollback`|...), `commit_sha`, `diff_summary` (text), `created_at`.

### test_results
- **Purpose:** structured test run outcomes.
- **Fields:** `id`, `mission_id` (FK), `passed_count`, `failed_count`, `details` (jsonb, per-test breakdown), `created_at`.

### deployments
- **Purpose:** DEPLOY/OBSERVE phase outcomes.
- **Fields:** `id`, `mission_id` (FK), `status`, `evidence` (jsonb), `created_at`.

### events
- **Purpose:** the superset event log; every other table's row creation also emits a corresponding `events` row, enabling full trajectory reconstruction from one table if needed.
- **Fields:** `id`, `mission_id` (FK), `event_type`, `payload` (jsonb), `correlation_id`, `created_at`.
- **Indexes:** `mission_id, created_at`, `correlation_id`.

### experiments
- **Purpose:** groups missions run under a controlled condition (A/B/C) for benchmark/research purposes.
- **Fields:** `id`, `name`, `condition` (`generalist`|`loose_multi_agent`|`nexus`), `config` (jsonb), `created_at`.

### benchmark_tasks
- **Purpose:** definition of a benchmark mission task.
- **Fields:** `id`, `name`, `category`, `complexity_level` (1–5), `definition` (jsonb — full task spec per `15-benchmark-specification.md`, **excluding** hidden acceptance tests), `hidden_acceptance_tests` (jsonb — the hidden test suite and its expected outcomes; see §Access Control below), `created_at`.
- **Access control:** `hidden_acceptance_tests` is never included in any query result or context assembly path that feeds an agent (Planner, Coder, Tester, Debugger, Verifier) or a baseline condition (A/B). Only the Independent Evaluator component and the benchmark task-authoring tooling may read this column. This is enforced at the persistence-layer repository method level (a separate `BenchmarkTaskRepository.get_for_agent()` that never selects this column, vs `get_for_evaluator()` that does), not merely by convention — see `08-security-specification.md` §"Hidden Evaluator Isolation".

### benchmark_evaluations
- **Purpose:** the Independent Evaluator's final, authoritative scoring of a mission run against a benchmark task's hidden acceptance tests — distinct from and never derived from `test_results` or `verifications` (which reflect agent-authored/agent-triggered evidence). See `15-benchmark-specification.md` §Independent Evaluation.
- **Fields:** `id`, `mission_id` (FK), `benchmark_task_id` (FK), `passed` (bool — the authoritative benchmark pass/fail), `hidden_test_results` (jsonb — per-hidden-test pass/fail detail), `ground_truth_outcome` (the task's authored `expected_outcome`, copied at evaluation time for auditability), `matched_ground_truth` (bool — did the mission's actual terminal status, e.g. `released`, match the ground-truth expectation), `created_at`.
- **Indexes:** `mission_id` (unique — one evaluation per mission), `benchmark_task_id`.
- **Relationship to other evidence:** a mission's `missions.status == "released"` reflects NEXUS's own (agent-evidence-gated) belief that it succeeded; `benchmark_evaluations.passed` reflects the independent, ground-truth check. These can disagree — a mission can be `released` and still fail `benchmark_evaluations` (a false positive from NEXUS's own perspective), which is itself a first-class, reportable outcome (see `17-evaluation-metrics.md` §"False-Release Rate").

## Retention Considerations

All trajectory data is retained for research reproducibility (`25-reproducibility-plan.md`) — no automatic pruning in V1. If storage growth becomes a concern at V2 scale (50–100 missions), an archival strategy (export to cold storage) is an OPEN QUESTION, not designed here.
