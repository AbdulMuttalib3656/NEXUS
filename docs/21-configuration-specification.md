# 21 — Configuration Specification

Cross-references: `08-security-specification.md` §11–13, `10-deployment-plan.md` §7.

## Environment Variables

| Variable | Required | Purpose |
|---|---|---|
| `DATABASE_URL` | yes | PostgreSQL connection string |
| `GROQ_API_KEY` | yes | LLM provider credential |
| `NEXUS_API_KEY` | yes | API auth key (see `07-api-specification.md` §2) |
| `DOCKER_HOST` | no | override Docker socket path if non-default |
| `LOG_LEVEL` | no | default `INFO` |
| `NEXUS_ENV` | no | `development`\|`test`\|`production`, default `development` |

## Model Configuration

| Setting | Default | Notes |
|---|---|---|
| `LLM_MODEL` | DECISION REQUIRED — verify current Groq model catalog at implementation time | see `05-ai-specification.md` §3 |
| `LLM_TEMPERATURE` | 0.2 (proposed) | lower temperature favors determinism for reproducibility |
| `LLM_MAX_TOKENS_PLANNER` | OPEN QUESTION | tune per real usage |
| `LLM_MAX_TOKENS_CODER` | OPEN QUESTION | likely largest budget of the five agents |
| `LLM_MAX_TOKENS_TESTER` | OPEN QUESTION | |
| `LLM_MAX_TOKENS_DEBUGGER` | OPEN QUESTION | |
| `LLM_MAX_TOKENS_VERIFIER` | OPEN QUESTION | |
| `LLM_RETRY_COUNT` | 3 (proposed) | see `05-ai-specification.md` §9 |
| `LLM_RETRY_BACKOFF_SECONDS` | 2,4,8 (proposed) | exponential |

## API Configuration

| Setting | Default |
|---|---|
| `API_BASE_PATH` | `/api/v1` |
| `API_RATE_LIMIT` | none in V1 (single-user assumption) |

## Database Configuration

| Setting | Default |
|---|---|
| `DB_POOL_SIZE` | 5 (proposed, adequate for single-machine sequential execution) |
| `DB_ECHO_SQL` | `false` (true only for local debugging) |

## Docker Configuration

| Setting | Default |
|---|---|
| `EXEC_CPU_LIMIT` | 1 core (proposed) |
| `EXEC_MEMORY_LIMIT_MB` | 512 (proposed) |
| `EXEC_NETWORK_ENABLED_SETUP` | true (dependency install step) |
| `EXEC_NETWORK_ENABLED_RUNTIME` | false (test/execution step, see `08-security-specification.md` §8) |

## Execution Limits

| Setting | Default |
|---|---|
| `STATE_TIMEOUT_PLAN_SECONDS` | 300 (proposed) |
| `STATE_TIMEOUT_IMPLEMENT_SECONDS` | 600 (proposed) |
| `STATE_TIMEOUT_TEST_SECONDS` | 120 (proposed, per `14-tool-execution-specification.md` shell tool) |
| `STATE_TIMEOUT_DEPLOY_SECONDS` | 300 (proposed) |
| `STATE_TIMEOUT_OBSERVE_SECONDS` | 60 (proposed) |
| `STATE_TIMEOUT_DIAGNOSE_SECONDS` | 300 (proposed) |
| `STATE_TIMEOUT_REPAIR_SECONDS` | 600 (proposed) |

All timeout defaults above are marked DECISION REQUIRED/proposed pending real-world tuning; they are configuration, not hardcoded, specifically so they can be adjusted without a code change (see `20-development-roadmap.md` Phase 5 for where real tuning data will come from).

## Retry Limits

| Setting | Default |
|---|---|
| `RECOVERY_MAX_ATTEMPTS` | 3 (proposed, see `18-failure-recovery-specification.md` §9) |

## Benchmark Configuration

| Setting | Default |
|---|---|
| `BENCHMARK_TASK_DIR` | `benchmarks/tasks/` |
| `BENCHMARK_REPETITIONS_V2` | 3 (proposed, OPEN QUESTION, see `16-experiment-design.md` §Repetitions) |

## Logging Configuration

| Setting | Default |
|---|---|
| `LOG_FORMAT` | `json` |
| `LOG_REDACT_PATTERNS` | built-in list of secret-like patterns (API keys, tokens) — extensible via config, not hardcoded exhaustively |

## `.env.example`

See the file at the project root (`project/.env.example`). It documents every variable above with a placeholder, never a real value.

## Secrets Handling

Secrets must never be committed; `.gitignore` excludes `.env` (see `project/.gitignore`). This is enforced by process (documented here and in `AGENTS.md`), not by a runtime check in V1 (a pre-commit secret-scanning hook is a reasonable future addition — OPEN QUESTION, not committed to for V1 given non-goal of excessive tooling complexity).
