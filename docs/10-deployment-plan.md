# 10 — Deployment Plan

V1 prioritizes local, reproducible deployment. Cloud deployment is optional and out of the critical path.

## 1. Local Development

`docker compose up` brings up PostgreSQL, backend, and (optionally) frontend dev server. Backend can also run outside Docker via `uvicorn` for faster iteration, pointed at the Dockerized Postgres.

## 2. Docker Compose Architecture

```mermaid
flowchart TD
    Compose[docker-compose.yml] --> PG[(postgres)]
    Compose --> Backend[nexus-backend]
    Compose --> Frontend[nexus-frontend]
    Backend --> PG
    Backend -.->|spawns ephemeral| ExecContainers[mission execution containers]
```

## 3. PostgreSQL

Single `postgres:16` (version to be confirmed against current stable at implementation time — OPEN QUESTION) container with a named volume for data persistence; migrations applied via Alembic on backend startup or explicit `scripts/migrate.sh`.

## 4. Backend

FastAPI app served via `uvicorn`; Dockerfile builds from the `app/` package using `uv sync` against the committed `pyproject.toml` + `uv.lock` (audit addition — now that `25-reproducibility-plan.md` has decided `uv` as the dependency tool, the backend image build should use it directly rather than a generic `pip install .`, so the built image's dependency versions exactly match the locked, reproducible set).

## 5. Frontend

React app; in local dev, served via its own dev server proxying API calls to the backend; production build served as static files (DECISION REQUIRED on final static-serving approach — default: separate lightweight static server, not bundled into the FastAPI process, to keep concerns separate).

## 6. Worker/Execution Environment

Mission execution runs as background async tasks within the backend process for V1 (see `04-software-architecture.md` §16), spawning ephemeral Docker containers for isolated code execution. A separate worker process is a future option if concurrency needs grow.

## 7. Environment Variables

Documented in `.env.example` and `21-configuration-specification.md`. Required at minimum: `DATABASE_URL`, `GROQ_API_KEY`, `NEXUS_API_KEY`, Docker socket path if non-default.

## 8. Secrets

Never committed. Local dev uses `.env` (git-ignored); any future hosted deployment would use the platform's secret manager (out of scope to specify further in V1).

## 9. Database Migration

Alembic migrations versioned in `migrations/`; applied explicitly, never auto-generated and auto-applied silently in production-like environments.

## 10. Logging

Structured JSON logs to stdout in all environments, consumable by `docker compose logs` locally; no dedicated log aggregation platform in V1 (non-goal: complex observability platform).

## 11. Health Checks

Docker Compose healthcheck hitting `GET /api/v1/health/ready`; container restarts on repeated failure per Compose's restart policy.

## 12. Backup

Local dev: Postgres volume is the backup unit; a `scripts/backup.sh` can `pg_dump` on demand. No automated backup schedule in V1 (ASSUMPTION: not needed for a research/portfolio system running locally).

## 13. Recovery

Restoring from a `pg_dump` backup is a manual, documented procedure in `scripts/`, not an automated feature in V1.

## 14. Production Considerations

If a future hosted deployment is pursued: managed Postgres, container registry for the backend image, and a process manager/orchestrator sized appropriately (explicitly NOT Kubernetes per non-goals) — this remains an OPEN QUESTION / future extension, not designed further here.

## 15. CI/CD

DECISION REQUIRED: GitHub Actions (or equivalent) running lint, unit tests, and integration tests on PR; no automatic deployment in V1 given local-first scope. Default proposed: lint + unit + integration on every PR; system/benchmark tests run manually or on a schedule given their cost (LLM calls, Docker time).

## 16. Deployment Security

Same constraints as `08-security-specification.md` apply to any deployed environment: no secrets in images, no unrestricted host access, Docker isolation for all generated-code execution regardless of where the backend itself runs.
