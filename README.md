# NEXUS

**Verified autonomous software engineering.** Describe a feature or point NEXUS at a
repository. Five specialist AI agents plan, write, test and repair the change inside a
Docker sandbox, and it ships only after hidden acceptance tests pass.

![CI](https://github.com/AbdulMuttalib3656/NEXUS/actions/workflows/ci.yml/badge.svg)
![Python](https://img.shields.io/badge/python-3.11%20%7C%203.12-3776ab)
![License](https://img.shields.io/badge/license-MIT-green)

**Live demo:** https://nexus-v2qc.onrender.com/ *(hosted on Render Free; may take ~50 s to wake from idle)*

![NEXUS overview](docs/screenshots/overview.png)

## Why

Code-generating agents are good at producing code that *looks* right. NEXUS is built
around the opposite question: **how do you know it is right?**

- **Evidence, not opinions.** A deterministic state machine decides every step from test
  results, exit codes and diffs. The LLM never decides that work is finished.
- **Isolated execution.** Generated code only runs in containers with CPU, memory, network
  and time limits.
- **Recoverable by design.** Every good step is a git checkpoint. Failed repairs roll back.
- **An independent judge.** Release is decided by hidden tests that no agent can read.

## By the numbers

| | |
|---|---|
| **End-to-end live run** | Demo task went PLAN → RELEASE in **95 s** using **3 LLM calls** and **7,094 tokens**, at a cost of **$0.0045**, and passed the hidden tests |
| **False releases** | **0** across 54 live benchmark missions judged by hidden tests |
| **Tests** | **391** (369 unit and security, 22 Docker integration), all passing in CI |
| **Coverage** | **78.8%** line coverage of `app/` |
| **Codebase** | ~12k lines of application code, ~8k lines of tests |
| **Benchmark** | **15/18 (83.3%)** passed hidden acceptance tests across 3 sample services, **0** false releases, **182.2 s** median time to release ([results](benchmarks/results/nexus_benchmark.json)) |

## Architecture

```mermaid
flowchart LR
    UI[Dashboard<br/>vanilla JS] -->|REST + SSE| API[FastAPI<br/>API key + rate limit]
    API --> SVC[Mission service]
    SVC --> CTRL[Lifecycle controller]
    CTRL <-->|evidence| SM[State machine<br/>transition guards]
    CTRL --> AG[Agents<br/>planner · coder · tester<br/>debugger · verifier]
    AG --> LLM[LLM provider<br/>Groq + call budget]
    AG --> TOOLS[Permission-checked tools<br/>fs · shell · git · http]
    TOOLS --> SBX[Docker sandbox]
    TOOLS --> GIT[Git checkpoints<br/>+ rollback]
    CTRL --> EVAL[Independent evaluator<br/>hidden tests]
    EVAL --> SBX
    SVC --> GH[GitHub PR<br/>on release]
```

### Mission lifecycle

```mermaid
stateDiagram-v2
    direction LR
    [*] --> PLAN
    PLAN --> IMPLEMENT
    IMPLEMENT --> TEST
    IMPLEMENT --> DIAGNOSE: bad first attempt
    TEST --> DEPLOY
    DEPLOY --> OBSERVE
    OBSERVE --> VERIFY
    VERIFY --> RELEASE: hidden tests pass
    TEST --> DIAGNOSE
    VERIFY --> DIAGNOSE
    DIAGNOSE --> REPAIR
    REPAIR --> VERIFY
    DIAGNOSE --> ROLLBACK: budget spent
    ROLLBACK --> FAILED
    RELEASE --> [*]
```

Each arrow has a guard. For example, `TEST → DEPLOY` needs a test report with
`failed_count == 0`, and `VERIFY → RELEASE` needs the evaluator's pass. Recovery is
bounded by a retry budget, and repeated identical hypotheses are rejected, so the
debugger can't loop. See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for details.

## Features

| | |
|---|---|
| **Three ways in** | Build a new project from a spec, change an existing repo, or run 20 curated demo tasks |
| **Live mission view** | Lifecycle pipeline, token and cost telemetry, event timeline with raw evidence |
| **Artifact browser** | Inspect the generated file tree, source and git diff for every mission |
| **GitHub publishing** | `POST /api/v1/missions/{id}/publish` opens a PR, only for released missions |
| **Security** | API key on writes, per-IP rate limiting, strict CORS, path-jail for all file access, secrets stripped from sandboxes |
| **Benchmark harness** | 18 tasks with hidden tests, fault injection, and three comparable agent setups |

## Screenshots

| Released mission | Evidence and criteria |
|---|---|
| ![Mission](docs/screenshots/mission_release.png) | ![Evidence](docs/screenshots/mission_evidence.png) |
| **Build from a spec** | **Demo catalog** |
| ![Build](docs/screenshots/build_new.png) | ![Demos](docs/screenshots/demo_catalog.png) |

## Quick start

```bash
git clone https://github.com/AbdulMuttalib3656/NEXUS.git && cd NEXUS
pip install -e ".[dev]"
printf "GROQ_API_KEY=...\nNEXUS_API_KEY=...\nDATABASE_URL=sqlite:///data/nexus.db\n" > .env
uvicorn app.main:app
```

Open http://127.0.0.1:8000. Docker must be running. The dashboard asks for your
`NEXUS_API_KEY` the first time you start a mission.

With Docker Compose: `docker compose up --build`. To host it on a server, see
[docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## Tests

```bash
pytest tests/unit tests/security    # 369 tests, no Docker needed
pytest tests/integration            # 22 tests against real Docker and git
```

CI runs both suites on Python 3.11 and 3.12 on every push and reports coverage.

## Run the benchmark yourself

```bash
python scripts/setup_benchmark_repos.py
python scripts/run_nexus_benchmark.py     # needs GROQ_API_KEY; resumable
```

Results are written to `benchmarks/results/` (published run: [benchmarks/results/nexus_benchmark.json](benchmarks/results/nexus_benchmark.json)).

### Live benchmark results (`openai/gpt-oss-120b`)

Executed with `python scripts/run_nexus_benchmark.py` against the 18 benchmark tasks and judged in isolated Docker containers (`python:3.11-slim`) by the Independent Evaluator (`--summary`: **15/18 passed (83.3%)**, **0 false releases**, **182.2 s median time to release**, **0 skipped for provider limits**).

| Task | Terminal State | Hidden Tests | Containerized | Duration |
|---|---|---|---|---|
| `V1-API-01` | `RELEASE` | 3/3 passed | Yes | 97.8 s |
| `V1-BUG-01` | `RELEASE` | 2/2 passed | Yes | 245.7 s |
| `V1-BUG-02` | `RELEASE` | 2/2 passed | Yes | 280.8 s |
| `V1-BUG-03` | `RELEASE` | 2/2 passed | Yes | 350.2 s |
| `V1-CFG-01` | `RELEASE` | 2/2 passed | Yes | 310.9 s |
| `V1-CROSS-01` | `RELEASE` | 2/2 passed | Yes | 182.1 s |
| `V1-CROSS-02` | `RELEASE` | 3/3 passed | Yes | 173.6 s |
| `V1-DEP-01` | `RELEASE` | 2/2 passed | Yes | 41.0 s |
| `V1-DEPFAIL-01` | `FAILED` | Failed (not released) | — | 295.3 s |
| `V1-FEAT-01` | `RELEASE` | 3/3 passed | Yes | 443.8 s |
| `V1-FEAT-02` | `RELEASE` | 3/3 passed | Yes | 177.7 s |
| `V1-REGREC-01` | `FAILED` | Failed (not released) | — | 395.3 s |
| `V1-REGREC-02` | `RELEASE` | 2/2 passed | Yes | 80.5 s |
| `V1-RUNFAIL-01` | `RELEASE` | 2/2 passed | Yes | 153.2 s |
| `V1-TST-01` | `RELEASE` | 2/2 passed | Yes | 182.2 s |
| `V1-TST-02` | `RELEASE` | 2/2 passed | Yes | 369.7 s |
| `V1-VAL-01` | `FAILED` | Failed (not released) | — | 470.0 s |
| `V1-VAL-02` | `RELEASE` | 2/2 passed | Yes | 436.5 s |

## Project layout

```
app/
  agents/        planner, coder, tester, debugger, verifier + prompts
  state_machine/ states, transition table, evidence guards
  controller/    lifecycle runner (the only place state changes)
  tools/         permission-checked tools
  execution/     Docker sandbox
  git/           checkpoints and rollback
  benchmark/     tasks, conditions, fault injection, hidden evaluator
  api/ services/ FastAPI routes, auth guard, mission + publish services
frontend/        dashboard
tests/           unit, security, integration, system
```

## License

MIT
