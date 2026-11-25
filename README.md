# NEXUS
**Autonomous Software Engineering Orchestrator**

NEXUS is an autonomous software-engineering orchestrator and control platform designed to solve the challenge of **long-horizon autonomous software engineering**. Rather than treating software engineering as one-shot code generation, NEXUS governs the complete multi-stage software lifecycle:

$$\text{Requirement} \longrightarrow \text{Planning} \longrightarrow \text{Implementation} \longrightarrow \text{Testing} \longrightarrow \text{Deployment} \longrightarrow \text{Observation} \longrightarrow \text{Diagnosis} \longrightarrow \text{Repair} \longrightarrow \text{Verification} \longrightarrow \text{Release}$$

NEXUS maintains explicit lifecycle state, persistent execution telemetry, specialist agent collaboration, evidence-based transitions, controlled tool execution, automated Git checkpoints, deterministic rollback, and container-isolated independent evaluation.

---

## 1. Core Engineering Capabilities

NEXUS provides three primary operational workflows:

```
┌────────────────────────────────────────────────────────────────────────┐
│                          NEXUS ENTRY MODES                             │
├───────────────────────┬────────────────────────┬───────────────────────┤
│       BUILD NEW       │  EXISTING REPOSITORY   │         DEMO          │
│  "Describe what you   │ "Give NEXUS a codebase │ "Watch NEXUS engineer │
│    want to build"     │  and an engineering    │   real software on    │
│                       │        task"           │  curated codebases"   │
└───────────────────────┴────────────────────────┴───────────────────────┘
```

### A. Build New (From-Scratch Project Synthesis)
A user describes a project in natural language (e.g., *"Build a task management API with users, projects, tasks, priorities, filtering, pagination, validation, automated tests and Docker support"*). NEXUS executes the entire lifecycle:
1. Interprets requirements and synthesizes specifications.
2. Scaffolds a **physical project on disk** (`builds/{project_name}_{uuid}/`) containing `src/`, `tests/`, `pyproject.toml`, `Dockerfile`, `README.md`, and an initialized `.git` repository.
3. Implements features across multiple files.
4. Executes unit and integration tests.
5. Verifies criteria and creates Git commits.

### B. Existing Repository Mode
Direct NEXUS to an existing local Git codebase with a specific engineering task and verifiable acceptance criteria:
1. Validates repository health, HEAD SHA, clean working tree, and branch status.
2. Creates an ephemeral isolated workspace and pre-mission Git checkpoint.
3. Specialist agents inspect code, plan edits, write patches, run tests, diagnose regressions, and apply repairs.
4. Provides real-time streaming diffs, test logs, telemetry, and commit SHAs.

### C. Curated Demo Mode (6 Repositories, 20 Tasks)
A turnkey demonstration environment running against real, independent Git repositories with frozen canonical baseline commits:
- **6 Canonical Git Repositories:**
  1. `mini-api` (FastAPI + Item CRUD + Validation)
  2. `taskflow` (FastAPI + SQLite + Users, Projects, Tasks, Priorities, Pagination)
  3. `analytics-pipeline` (Data engineering: CSV ingestion, transformation, aggregation, reporting)
  4. `notify-service` (Queue abstraction, retry logic, deterministic delivery adapter)
  5. `store-api` (E-commerce: products, inventory reservation, orders, cancellation)
  6. `opsboard` (DevOps: service health monitoring, metrics, incident logs, Docker deployment)
- **20 Curated Tasks (Easy $\rightarrow$ Intermediate $\rightarrow$ Hard $\rightarrow$ Very Hard):**
  From metadata enrichment to cross-module inventory consistency, fault diagnosis, and regression repair.
- **Zero Cross-Contamination:** Every Demo mission is executed in an isolated clone started from the canonical baseline commit SHA.

---

## 2. Architecture & Lifecycle State Machine

```mermaid
flowchart TD
    User([Software Engineer / Operator]) --> WebUI[Operational Control Center / Web UI]
    WebUI --> API[FastAPI REST API / SSE Event Stream]
    API --> Service[Mission Service / Demo Service / Build New Service]
    Service --> Controller[Lifecycle Controller]
    Controller --> SM[Deterministic State Machine]
    SM --> SpecialistAgents[Specialist Agents: Planner, Coder, Tester, Debugger, Verifier]
    SpecialistAgents --> ToolRegistry[Tool Registry & Permission Guardrails]
    ToolRegistry --> Workspace[(Isolated Git Workspace)]
    ToolRegistry --> Evidence[Structured Evidence]
    Evidence --> TransEval[Transition Evaluator]
    TransEval --> SM
    Controller --> DockerEval[Independent Containerized Evaluator]
    DockerEval --> Result[Evaluation Result & Divergence Certification]
```

### Deterministic 12-State Lifecycle

```
PLAN ──> IMPLEMENT ──> TEST ──> DEPLOY ──> OBSERVE ──> VERIFY ──> RELEASE
                         │                                 ▲
                         ▼                                 │
                      DIAGNOSE <──> REPAIR ────────────────┘
                         │
                         ▼
                      ROLLBACK (Git Checkpoint Restoration) / FAILED
```

- **PLAN:** Planner Agent produces criteria-mapped implementation steps.
- **IMPLEMENT:** Coder Agent applies code modifications and creates Git commits.
- **TEST:** Tester Agent executes tests and collects structured pass/fail counts.
- **DEPLOY & OBSERVE:** Controller mediates deployment and stability windows.
- **DIAGNOSE & REPAIR:** Debugger Agent analyzes failure logs, formulates hypotheses with anti-loop protection, and applies corrective patches.
- **VERIFY:** Strictly read-only Verifier Agent confirms criteria satisfaction.
- **RELEASE / ROLLBACK / FAILED / CANCELLED:** Terminal states backed by immutable cryptographic event logs.

---

## 3. Specialist Agents & Tool Permissions

| Agent | Responsibility | Permitted Tools | Mutates Files |
|---|---|---|:---:|
| **Planner** | Produces acceptance-criteria-mapped implementation plan | `repo_inspect`, `filesystem` (read-only) | No |
| **Coder** | Implements plan changes and produces Git commits | `filesystem` (read/write), `git` (controlled commit/diff) | Yes |
| **Tester** | Authors and runs repository unit/functional tests | `shell` (allowlisted pytest/python), `filesystem` | Yes |
| **Debugger** | Analyzes failure logs and produces minimal bug repairs | `repo_inspect`, `filesystem`, `git`, `shell` | Yes |
| **Verifier** | Independently assesses criteria satisfaction | `repo_inspect`, `filesystem` (read-only), `shell` (tests) | No |

*No agent can directly transition the state machine. Transitions occur only when the deterministic Transition Evaluator validates structured Evidence payloads.*

---

## 4. Security & Guardrails

- **Workspace Jail:** Path traversal attempts (`../`, symlink escapes, absolute paths outside workspace) are blocked deterministically.
- **Shell Allowlist:** Arbitrary command execution is forbidden; only allowlisted tools (`pytest`, `python`, `git`) with strict flag validation are permitted.
- **Secret Redaction:** Automated regex masking scrubs API keys (`gsk_`, `sk-`, Bearer tokens) across all logs, telemetry, and API outputs.
- **Three-Tier Verification Distinction:**
  1. *Repository Tests:* Tests authored by the codebase or Tester Agent.
  2. *NEXUS Verification:* Verifier Agent read-only confirmation of criteria.
  3. *Independent Evaluation:* Ephemeral Docker container running hidden acceptance tests in isolated network sandbox. Hidden tests are never mounted into agent workspaces.

---

## 5. Quickstart & Installation

### Requirements
- Python 3.11+
- [uv](https://docs.astral.sh/uv/) package manager
- Git
- Docker Desktop (for containerized execution and independent evaluation)

### Setup & Launch

```bash
# 1. Clone repository
git clone https://github.com/your-org/nexus.git
cd nexus

# 2. Install dependencies
uv sync

# 3. Configure environment
cp .env.example .env
# Edit .env to set GROQ_API_KEY if using live Groq LLM

# 4. Launch the application server
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open your browser to:
```
http://127.0.0.1:8000/
```

---

## 6. REST API Reference

| Endpoint | Method | Description |
|---|---|---|
| `/api/v1/health/ready` | `GET` | Readiness check (Docker daemon status & LLM configuration) |
| `/api/v1/validate-repository` | `POST` | Validates a local Git repository before starting a mission |
| `/api/v1/missions` | `POST` | Creates a new autonomous software mission |
| `/api/v1/missions/{id}/start` | `POST` | Starts autonomous execution |
| `/api/v1/missions/{id}` | `GET` | Fetches mission state, files changed, diffs, and verification |
| `/api/v1/missions/{id}/stream` | `GET` | Server-Sent Events (SSE) real-time event stream |
| `/api/v1/missions` | `GET` | Lists all historical missions |
| `/api/v1/demo/repositories` | `GET` | Lists the 6 curated Demo repositories and metadata |
| `/api/v1/demo/tasks` | `GET` | Lists the 20 Demo tasks (supports `?repository=` filter) |
| `/api/v1/demo/start` | `POST` | Launches a Demo task in an ephemeral isolated workspace |
| `/api/v1/build-new` | `POST` | Scaffolds a new project on disk and runs the full lifecycle |

---

## 7. Testing & Quality Assurance

Run the complete test suite:

```bash
# Run full regression suite (355 tests)
uv run pytest tests/ -v --tb=short

# Run linter
uv run ruff check app/ tests/
```

---

## 8. License

See [`LICENSE`](LICENSE).
