# NEXUS

![CI](https://github.com/AbdulMuttalib3656/NEXUS/actions/workflows/ci.yml/badge.svg)

NEXUS is my capstone project: a multi-agent system that takes a software task
from requirement to a verified release, instead of generating code in one shot
and hoping it works.

A mission moves through an explicit lifecycle:

```
PLAN -> IMPLEMENT -> TEST -> DIAGNOSE -> REPAIR -> VERIFY -> RELEASE
```

Every transition is decided by deterministic code using evidence (test results,
exit codes, diffs). The LLM agents produce that evidence, but they never move the
mission forward on their own.

![A real mission released by NEXUS](docs/screenshots/mission_release.png)

*A real run: the "health metadata" demo task went PLAN to RELEASE in 95 s with a live LLM.
It used 3 LLM calls and 7,094 tokens, cost about $0.0045, and passed the hidden evaluator.*

## What it does

- **Five specialist agents** – planner, coder, tester, debugger and verifier, each
  limited to the tools listed in its contract.
- **State machine controller** – the only place mission status can change.
- **Sandboxed execution** – generated code runs in Docker with CPU, memory and
  timeout limits, never on the host.
- **Git checkpoints and rollback** – each step is committed, and a failed repair
  rolls back to the last good state.
- **Bounded recovery** – retry budgets and repeated-hypothesis detection stop the
  agents from looping on the same wrong fix.
- **Independent evaluator** – hidden acceptance tests that agents can't read
  decide whether a release actually passes.
- **Benchmark harness** – compares NEXUS against single-agent baselines, with
  fault injection.
- **Web dashboard** – start missions and watch the lifecycle, files, diffs and
  final report live.
- **Open a PR on release** – a released mission can be pushed to GitHub as a pull
  request (`POST /api/v1/missions/{id}/publish`).
- **Hardened API** – API key on every write, per-IP rate limiting, locked-down CORS.

## Results

From a 54-mission live pilot (18 tasks × 3 conditions, judged by hidden tests):

| | Pass rate | Incomplete runs | False releases |
|---|---|---|---|
| Single agent | 66.7% | 2 | 0 |
| Loosely coordinated agents | 22.2% | 0 | 0 |
| **NEXUS** | **38.9%** | **0** | **0** |

The state machine made the same agents 1.75× more successful than loose
coordination, and no mission ever ended in an undefined state. A single agent still
wins on short tasks. [docs/RESULTS.md](docs/RESULTS.md) has the details and the
honest limitations.

**Quality:** 391 tests (369 unit/security + 22 Docker integration), 78.8% line
coverage, CI on Python 3.11 and 3.12.

## Architecture

```
frontend/  ->  app/api (FastAPI)  ->  app/services  ->  app/controller
                                                         |
          app/state_machine  <-  evidence  <-  app/agents (LLM via app/llm)
                                                         |
                          app/tools  ->  app/execution (Docker)  +  app/git
```

More detail: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Screenshots

| Overview | Build new project |
|---|---|
| ![Overview](docs/screenshots/overview.png) | ![Build new](docs/screenshots/build_new.png) |
| **Demo catalog** | **Evidence and acceptance criteria** |
| ![Demo catalog](docs/screenshots/demo_catalog.png) | ![Evidence](docs/screenshots/mission_evidence.png) |

## Running it

```bash
printf "GROQ_API_KEY=...
NEXUS_API_KEY=...
DATABASE_URL=sqlite:///data/nexus.db
" > .env
pip install -e ".[dev]"
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000. Docker must be running for sandboxed execution.

Write requests need the `NEXUS_API_KEY` from your `.env`. The dashboard asks for it
once. To deploy on a server, see [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

Or with Docker Compose:

```bash
docker compose up --build
```

## Tests

```bash
pytest tests/unit tests/security       # fast, no Docker needed (369 tests)
pytest tests/integration               # needs Docker (22 tests)
```

CI runs both suites on every push, with a coverage report.

## Benchmarks

Task definitions are in `benchmarks/tasks/`. Run `python scripts/setup_benchmark_repos.py`
to create the fixture repos. Raw pilot data is in `benchmarks/results/`.

## Demo

A recorded walkthrough is in `artifacts/videos/nexus_final_product_demo.mp4`.
Record a fresh one with the app running:
`python scripts/record_product_demo.py`.

## License

MIT, see [LICENSE](LICENSE).
