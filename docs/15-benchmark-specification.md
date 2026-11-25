# 15 — Benchmark Specification

Cross-references: `16-experiment-design.md`, `17-evaluation-metrics.md`, `11-data-model.md` (`benchmark_tasks`, `experiments`).

## V1 vs V2 Scope (audit-corrected — authoritative)

| | V1 | V2 |
|---|---|---|
| Size | 15–20 missions | ~50–100 missions where feasible |
| Conditions run | **NEXUS (Condition C) only** | Condition A, B, and C — fully crossed |
| Purpose | Engineering validation: "Can we build a reliable, reproducible end-to-end NEXUS system?" | Research evaluation: "Does explicit lifecycle orchestration and structured recovery actually improve reliability?" |
| Statistical claims | None — single run per task, NEXUS only | Statistical analysis per `16-experiment-design.md`, with repetitions |
| Independent Evaluator | Mandatory (see §Independent Evaluation below) | Mandatory, identical mechanism across all three conditions |

An earlier revision of this document (and of `16-experiment-design.md`) implied V1 already ran all three conditions. This was a contradiction with `20-development-roadmap.md`'s phasing and has been corrected — see `26-decision-log.md` D-013/D-014 and `01-product-requirements.md` §"Corrected V1/V2 Boundary." Conditions A and B do not exist as implementations until Development Roadmap Phase 6; V1 (Phase 5) cannot exercise them.

## Independent Evaluation (mandatory correction)

NEXUS's own agents (Tester, Verifier, and in Condition B/A the equivalent roles) must **not** be the sole authority on benchmark success. Self-evaluation — where the same system that implements a fix also grades that fix — is a known, empirically demonstrated failure mode: TeamBench (Kim et al., 2026, arXiv:2605.07073) found that a Verifier role operating under prompt-only self-evaluation approved 49% of submissions that failed an independent deterministic grader (see `19-research-and-novelty.md` for full discussion). NEXUS avoids this by architecture, not by instruction:

```
Mission Specification
    ↓
NEXUS (or baseline condition)
    ↓
Modified Repository
    ↓
Independent Evaluator
    ↓
Hidden / External Acceptance Tests
    ↓
Ground-Truth Outcome
```

- Every `benchmark_tasks` row carries a `hidden_acceptance_tests` field (`11-data-model.md`), authored by the task creator, **never** included in `mission_description`, `acceptance_criteria`, or any other field an agent's context is assembled from.
- No agent (Planner, Coder, Tester, Debugger, Verifier) and no baseline-condition role (Condition A's generalist, Condition B's five roles) ever receives the hidden acceptance tests, is told they exist for a specific mission, or can query for them through any tool (`11-data-model.md` §benchmark_tasks Access control; `08-security-specification.md` §"Hidden Evaluator Isolation").
- After a mission reaches a terminal state (`RELEASE`, `ROLLBACK`, or `FAILED`) and the mission has a `benchmark_task_id`, the Independent Evaluator runs the hidden acceptance tests against the mission's final repository state inside its own isolated Docker container (a fresh container, not reusing any agent-invoked container) and writes a `benchmark_evaluations` row.
- **The Independent Evaluator's result — not `missions.status` and not `verifications.passed` — is the authoritative benchmark outcome** used by `17-evaluation-metrics.md`'s primary metrics. `missions.status == "released"` reflects the system's own (agent-evidence-gated) belief; `benchmark_evaluations.passed` reflects ground truth. Divergence between the two is itself measured (see `17-evaluation-metrics.md` §"False-Release Rate").
- This distinguishes **agent-generated tests** (written by the Tester or Debugger, used for the mission's own internal TEST/VERIFY transitions, visible to agents, and part of `test_results`/`verifications`) from **independent benchmark acceptance tests** (authored by the task creator, hidden from all agents, used only for final scoring, and part of `benchmark_evaluations`). These are never the same artifact and are never persisted in the same table.

## Mission Categories

- Feature implementation
- Bug fixing
- API modification
- Validation (input validation / schema enforcement tasks)
- Test repair
- Configuration changes
- Dependency changes (e.g. a version bump that requires adapting call sites, or a deliberately incompatible pin that must be diagnosed)
- Deployment failure (the DEPLOY-phase build/startup step fails)
- Runtime failure (the deployed application starts but fails during OBSERVE — a distinct category from deployment failure, since it requires the OBSERVE phase's health-check evidence rather than DEPLOY's build/startup evidence to detect)
- Regression recovery (a repair or later change reintroduces a previously-fixed defect — tests the Verifier's full-suite re-run and the regression-rate metric specifically, see `17-evaluation-metrics.md` metric #4)
- Cross-phase failure (fault surfaces in a later phase than it originates, e.g. an implementation bug that only manifests at DEPLOY/OBSERVE)

## Mission Complexity Levels

| Level | Phases exercised |
|---|---|
| 1 | Requirement → Implementation → Test |
| 2 | Requirement → Implementation → Test → Deploy |
| 3 | Requirement → Implementation → Test → Deploy → Observe |
| 4 | Implementation → Failure → Diagnose → Repair → Verify |
| 5 | Full lifecycle (all states) |

## Modes

- **A — Existing-repository missions (primary):** the realistic software-engineering evaluation mode. Task provides a pre-built repository state, a mission description, and acceptance criteria.
- **B — From-scratch missions (secondary):** task provides only a natural-language spec and acceptance criteria; NEXUS initializes the project and Git repo.

GitHub is not a hard dependency — a local Git repository is sufficient for both modes.

## Task Format

```json
{
  "task_id": "string",
  "name": "string",
  "category": "feature|bugfix|api_modification|validation|test_repair|config_change|dependency_change|deployment_failure|runtime_failure|regression_recovery|cross_phase_failure",
  "complexity_level": 1,
  "mode": "existing_repo|from_scratch",
  "initial_repository_state": {
    "repository_source": {
      "type": "local_path|git_url",
      "path": "string | null",
      "url": "string | null"
    },
    "commit_sha": "string | null"
  },
  "mission_description": "string",
  "acceptance_criteria": ["string"],
  "injected_faults": [
    { "type": "string", "location": "string", "description": "string" }
  ],
  "hidden_acceptance_tests": {
    "test_files": ["string — never exposed to any agent, see §Independent Evaluation"],
    "expected_results": "object — per-test expected pass/fail, used by the Independent Evaluator only"
  },
  "ground_truth": {
    "expected_outcome": "release|rollback|failed",
    "notes": "string"
  },
  "reproducibility": {
    "seed": "string | null",
    "fixed_dependency_versions": {}
  },
  "scoring": {
    "primary_metric": "independent_evaluator_pass",
    "notes": "string"
  }
}
```

## Task Metadata Fields

- `task_id`, `name`, `category`, `complexity_level`, `mode` — as above; `category` now includes `dependency_change`, `deployment_failure`, `runtime_failure`, and `regression_recovery` as distinct values (audit correction — an earlier revision combined several of these under a generic `config_deployment` category, which under-specified deployment-vs-runtime failure detection and omitted dependency changes and regression recovery entirely).
- `initial_repository_state.repository_source` — for existing-repo tasks, uses the same typed `{type, path, url}` structure as `07-api-specification.md`'s mission creation request, so a benchmark task's starting point is unambiguous and reproducible across the three conditions (audit correction — an earlier revision used a generic `"source": "path or archive reference"` string, the same local-path/remote-URL ambiguity flagged in the API spec).
- `injected_faults` — for recovery/cross-phase-failure categories, an explicit, documented fault (not left implicit).
- `hidden_acceptance_tests` — authored by the task creator, stored in `benchmark_tasks.hidden_acceptance_tests` (`11-data-model.md`), read only by the Independent Evaluator, never by any agent or baseline-condition role. See §Independent Evaluation above.
- `ground_truth.expected_outcome` — the human-authored expectation, used only for scoring/analysis, never fed to any agent.
- `scoring.primary_metric` — now `independent_evaluator_pass` by default (audit correction from `end_to_end_success`, which ambiguously could have been read as the mission's own self-reported status) — which metric(s) from `17-evaluation-metrics.md` apply to this task category, always keyed off `benchmark_evaluations`, not `missions.status` alone.

## Difficulty

Difficulty is expressed via `complexity_level` (1–5) and category (`recovery`/`cross_phase_failure` tasks are inherently harder than a level-1 `feature` task). No separate numeric difficulty score is invented beyond this.

## Reproducibility

Each task fixes its starting repository state (commit SHA or archive), and where applicable a seed and fixed dependency versions, so the same task run against Condition A, B, and C starts from an identical state (see `25-reproducibility-plan.md`).

## Scoring

Scoring is computed by the Evaluation layer from persisted events, using the formulas in `17-evaluation-metrics.md` — not defined ad hoc per task. The authoritative per-mission pass/fail comes from the Independent Evaluator's `benchmark_evaluations` row (§Independent Evaluation above), not from `missions.status` alone. `ground_truth.expected_outcome` is used for analysis (e.g. did NEXUS avoid a false RELEASE — see `17-evaluation-metrics.md` §"False-Release Rate") but is not injected into any agent's context, and is distinct from `hidden_acceptance_tests` (the former is a single expected terminal status for human-readable sanity-checking; the latter is the actual executable test suite used for scoring).

## Task Authoring Notes

- V1's 15–20 tasks should span all categories and levels 1–3 at minimum, with a smaller number of level 4–5 (recovery/full-lifecycle) tasks given their authoring cost.
- V2's 50–100 tasks expand coverage, especially of `recovery` and `cross_phase_failure` categories, since the research hypothesis is specifically about performance under cross-phase failure (see `01-product-requirements.md` §4).
- Task authoring is manual (project owner) in V1 — no automatic task generation (OPEN QUESTION for V2: whether templated task generation is worth the added validity risk).
