# V1 Benchmark Metrics Report — Condition C (NEXUS)

Generated from persisted campaign records (`benchmarks/v1_results.json`).
Not a statistical claim and not a live-LLM coding evaluation.

## Run metadata

- Campaign: `v1_condition_c_2026_09_21`
- Timestamp (UTC): `2026-09-21T12:38:59Z`
- Condition: `condition_c`
- LLM: `StateAwareStubLLM` (deterministic; no Groq network calls)
- Hidden-test scoring mode: task `expected_results` (no Docker hidden-test execution in this run)
- Workspace: none (`repo_path=None`)
- Total missions attempted: **18** (corpus size 18)
- LLM stub calls (corpus): 72
- Duration: 0.09s

## Primary metrics

| Metric | Value | Denominator |
|---|---|---|
| End-to-end success rate | 100.0% | 18 missions |
| False-release rate | 0.0% | 18 released missions |
| Recovery success rate | n/a (denominator 0) | 0 missions that entered recovery |
| Phase-boundary failure rate | n/a (denominator 0) | 0 recorded failures |
| Regression rate | n/a (denominator 0) | 0 missions with at least one repair |

## Secondary metrics

| Metric | Value |
|---|---|
| Successful missions (evaluator passed) | 18 |
| First-pass success rate | 100.0% |
| Rollback frequency | 0.0% |
| Mean recovery attempts | 0.00 |
| Total failures recorded | 0 |

## Per-task results

| Task ID | Terminal state | Evaluator passed | Divergence |
|---|---|---|---|
| `V1-API-01` | RELEASE | yes | no |
| `V1-BUG-01` | RELEASE | yes | no |
| `V1-BUG-02` | RELEASE | yes | no |
| `V1-BUG-03` | RELEASE | yes | no |
| `V1-CFG-01` | RELEASE | yes | no |
| `V1-CROSS-01` | RELEASE | yes | no |
| `V1-CROSS-02` | RELEASE | yes | no |
| `V1-DEP-01` | RELEASE | yes | no |
| `V1-DEPFAIL-01` | RELEASE | yes | no |
| `V1-FEAT-01` | RELEASE | yes | no |
| `V1-FEAT-02` | RELEASE | yes | no |
| `V1-REGREC-01` | RELEASE | yes | no |
| `V1-REGREC-02` | RELEASE | yes | no |
| `V1-RUNFAIL-01` | RELEASE | yes | no |
| `V1-TST-01` | RELEASE | yes | no |
| `V1-TST-02` | RELEASE | yes | no |
| `V1-VAL-01` | RELEASE | yes | no |
| `V1-VAL-02` | RELEASE | yes | no |

## False-release injection (harness check)

This is **not** a corpus task. A synthetic mission is driven to `RELEASE`
while hidden `expected_results` are authored as fail. The Independent
Evaluator must set `divergence_detected=True`.

- Task ID: `V1-INJECT-FALSE-RELEASE`
- Terminal state: `RELEASE`
- Evaluator passed: `False`
- Divergence detected: `True`
- Harness check: **PASS**

## Interpretation constraints

- V1 is engineering validation of harness + Independent Evaluator wiring
  (`docs/15-benchmark-specification.md` §V1 vs V2 Scope).
- A stub-driven all-pass corpus is **not** evidence that NEXUS implements
  the 18 tasks correctly against real repositories.
- Zero false releases on the corpus does **not** license weakening the
  Independent Evaluator (`docs/20-development-roadmap.md` Phase 5 risk).
- Phase 6 (Baselines) is not authorized by this report; human acceptance
  of V1 results is required first.
