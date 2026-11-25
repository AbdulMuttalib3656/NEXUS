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

## Architecture

```
frontend/  ->  app/api (FastAPI)  ->  app/services  ->  app/controller
                                                         |
          app/state_machine  <-  evidence  <-  app/agents (LLM via app/llm)
                                                         |
                          app/tools  ->  app/execution (Docker)  +  app/git
```

The full design is in [docs/](docs/). Start with
`02-system-architecture.md` and `13-state-machine-specification.md`.

## Running it

```bash
cp .env.example .env          # add your GROQ_API_KEY
pip install -e ".[dev]"
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000. Docker must be running for sandboxed execution.

Or with Docker Compose:

```bash
docker compose up --build
```

## Tests

```bash
pytest tests/unit tests/security     # fast, no Docker needed (360 tests)
pytest tests/integration tests/system  # needs Docker
```

CI runs the unit and security suites on Python 3.11 and 3.12.

## Benchmarks

Task definitions are in `benchmarks/tasks/`. Run `python scripts/setup_benchmark_repos.py`
to create the fixture repos, then `python scripts/run_v2_campaign.py`. Results from
my runs are in `benchmarks/*_results.json` and the analysis reports.

## Demo

A recorded walkthrough is in `artifacts/videos/nexus_final_product_demo.mp4`.
Record a fresh one with the app running:
`python scripts/record_product_demo.py`.

## License

MIT, see [LICENSE](LICENSE).
