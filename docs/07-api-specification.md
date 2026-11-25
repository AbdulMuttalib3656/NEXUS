# 07 — API Specification

Cross-references: `11-data-model.md` (schemas must match), `04-software-architecture.md` §12.

## 1. API Conventions

- Base path: `/api/v1`
- JSON request/response bodies
- Resource-oriented REST endpoints, plural nouns
- Timestamps: ISO 8601 UTC
- IDs: UUIDv4 strings
- Errors: `{ "error": { "code": str, "message": str, "details": dict | null } }`

## 2. Authentication Strategy

DECISION REQUIRED: V1 default is a single static API key passed via `X-API-Key` header, validated against `NEXUS_API_KEY` env var. This matches the single-user, non-multi-tenant assumption in `01-product-requirements.md` §20. Multi-user auth (OAuth, per-user keys) is an explicit future extension, not V1 scope.

## 3. Mission APIs

**POST /api/v1/missions** — create a mission
Request:
```json
{
  "title": "string",
  "mode": "existing_repo | from_scratch",
  "repository_source": {
    "type": "local_path | git_url",
    "path": "string | null",
    "url": "string | null"
  },
  "spec_text": "string | null",
  "acceptance_criteria": ["string"],
  "config_overrides": {}
}
```
`repository_source` is required when `mode == "existing_repo"` and must be omitted (or null) when `mode == "from_scratch"`. Exactly one of `path`/`url` must be set, matching `repository_source.type` (`local_path` → `path` set, `url` null; `git_url` → `url` set, `path` null). This corrects an earlier draft that used a single ambiguous `repository_url` field for both local filesystem paths and remote Git URLs — audit correction, see `26-decision-log.md` D-013. GitHub is not required; `git_url` may point at any Git-accessible remote, and `local_path` is the common case for a developer's own machine (see `01-product-requirements.md` §18, `23-git-workflow.md`).

Response `201`:
```json
{ "mission_id": "uuid", "status": "created", "current_state": "PLAN" }
```
Errors: `400` invalid mode/missing required field/`repository_source` type-field mismatch, `401` missing/invalid API key.

**GET /api/v1/missions** — list missions (paginated, filterable by status)

**GET /api/v1/missions/{mission_id}** — mission detail

**POST /api/v1/missions/{mission_id}/cancel** — request cancellation → transitions mission to `CANCELLED`

## 4. Mission Status APIs

**GET /api/v1/missions/{mission_id}/status** — current state, elapsed time, active agent

## 5. State APIs

**GET /api/v1/missions/{mission_id}/states** — full state transition history with entry/exit evidence references

## 6. Agent APIs

**GET /api/v1/missions/{mission_id}/agent-actions** — chronological list of agent invocations

## 7. Tool APIs

**GET /api/v1/missions/{mission_id}/tool-calls** — chronological list of tool calls (secrets redacted)

## 8. Event APIs

**GET /api/v1/missions/{mission_id}/events** — the full raw event stream (superset used to reconstruct everything else)

## 9. Failure APIs

**GET /api/v1/missions/{mission_id}/failures** — failure records with classification and evidence

## 10. Recovery APIs

**GET /api/v1/missions/{mission_id}/recoveries** — repair attempts, linked failure, outcome

## 11. Verification APIs

**GET /api/v1/missions/{mission_id}/verifications** — Verifier judgments and evidence used

## 12. Git APIs

**GET /api/v1/missions/{mission_id}/git-operations** — commits, branches, diffs produced during the mission

## 13. Benchmark APIs

**POST /api/v1/benchmarks/{suite_id}/runs** — trigger a benchmark run across specified conditions (V1 payloads specify `conditions: ["nexus"]` only; V2 payloads may specify `["generalist", "loose_multi_agent", "nexus"]` once Phase 6 baselines exist — see `15-benchmark-specification.md` §V1 vs V2 Scope)
**GET /api/v1/benchmarks/{suite_id}/runs/{run_id}** — run status and per-mission results, including each mission's Independent Evaluator outcome (never the agent-authored test results alone)
**GET /api/v1/benchmarks/{suite_id}/runs/{run_id}/evaluations/{mission_id}** — the Independent Evaluator's hidden-acceptance-test result for one mission: pass/fail per hidden test, never returns the hidden test *implementation* itself (that would defeat its purpose — see `15-benchmark-specification.md` §Independent Evaluation, `08-security-specification.md` §"Hidden Evaluator Isolation")

## 14. Experiment APIs

**GET /api/v1/experiments/{experiment_id}** — experiment metadata (conditions, tasks, config) per `16-experiment-design.md`

## 15. Metrics APIs

**GET /api/v1/experiments/{experiment_id}/metrics** — computed metrics per condition, per `17-evaluation-metrics.md` formulas

## 16. Health APIs

**GET /api/v1/health** — liveness (process up)
**GET /api/v1/health/ready** — readiness (DB reachable, LLM provider configured, Docker reachable)

## Common Error Responses

| Status | Meaning |
|---|---|
| 400 | Validation error |
| 401 | Missing/invalid API key |
| 404 | Resource not found |
| 409 | Invalid state transition requested |
| 500 | Unhandled server error |
