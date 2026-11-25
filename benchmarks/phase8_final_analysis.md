# NEXUS Phase 8 — Final Live Feasibility Pilot Analysis

**Artifact Date:** 2026-10-01  
**Source Artifacts:**  
- Full Campaign Trajectories & Telemetry: [`benchmarks/results/live_pilot_54m_1790862404.json`](file:///C:/Users/user/Desktop/NEXUS/benchmarks/results/live_pilot_54m_1790862404.json)  
- Campaign Summary: [`benchmarks/results/live_pilot_summary_1790862404.json`](file:///C:/Users/user/Desktop/NEXUS/benchmarks/results/live_pilot_summary_1790862404.json)  
- Structured Metrics: [`benchmarks/phase8_final_analysis.json`](file:///C:/Users/user/Desktop/NEXUS/benchmarks/phase8_final_analysis.json)  
- Status: **RESEARCH PHASE FROZEN — READY FOR FRONTEND**

---

## 1. Executive Summary

The frozen live feasibility pilot of NEXUS executed a fully crossed design comprising **54 total mission executions** (18 benchmark tasks × 3 experimental conditions × 1 repetition) against a live LLM provider (`groq`, model `openai/gpt-oss-120b`). Evaluation was conducted strictly through an independent, containerized Docker test runner verifying hidden acceptance criteria.

The campaign completed with **100% of planned missions attempted** (54/54) and **109 logical LLM calls consumed** within the hard campaign budget of 150 calls. 

Key descriptive findings:
- **Condition A (Generalist single-agent):** 12 / 18 successes (66.67%), 4 failures (22.22%), 2 incomplete runs (11.11%).
- **Condition B (Loosely coordinated multi-agent):** 4 / 18 successes (22.22%), 14 failures (77.78%), 0 incomplete runs (0.00%).
- **Condition C (NEXUS state machine):** 7 / 18 successes (38.89%), 11 failures (61.11%), 0 incomplete runs (0.00%).
- **Recovery:** Condition C observed 1 recovery attempt on task `V1-CROSS-01`, which succeeded (1/1 = 100.00%). Zero recovery attempts occurred in Conditions A or B.
- **Hypothesis Assessment:** **INCONCLUSIVE**. The pilot demonstrates full engineering feasibility of the multi-agent state machine and isolated evaluation pipeline, but the data does not establish statistical superiority of the state machine over the single-agent generalist on this task corpus.

---

## 2. Experimental Setup & Controls

The pilot evaluated three conditions with strict controls held constant across all arms:

| Control Parameter | Value / Enforcement Mechanism |
|---|---|
| **Underlying LLM** | Groq API (`openai/gpt-oss-120b`), temperature 0.2 |
| **Execution Substrate** | Ephemeral Docker containers (`nexus-evaluator:latest`), 2 CPU cores, 4 GB RAM, 60s timeout |
| **Workspace Isolation** | Ephemeral host directories provisioned from origin repositories; torn down after execution |
| **Hidden Test Isolation** | Hidden tests stored strictly outside agent workspaces; injected only into the evaluation container |
| **Task Corpus** | 18 standardized tasks (`V1-API-01` to `V1-VAL-02`), complexity levels 1–5 |
| **Scheduling** | Interleaved randomized execution (`seed=42`) |
| **Budget Enforcement** | Atomic `CallBudgetManager`: 150 campaign calls, 10 calls/mission, 54 missions max |

---

## 3. Dataset Integrity Audit

A comprehensive audit of the raw campaign artifact (`live_pilot_54m_1790862404.json`) confirms:
- **Total Missions:** Exactly 54 mission records present.
- **Orthogonal Cells:** Exactly 18 tasks across Condition A (18), Condition B (18), and Condition C (18).
- **No Duplicates:** Zero duplicate `(task_id, condition, repetition)` records.
- **Telemetry Records:** Exactly 54 telemetry records matching all 54 trajectories and evaluations.
- **Evaluation Records:** Exactly 54 evaluation records, with 23 invoking ephemeral Docker containers for candidate releases.
- **Security Check:** Regex secret-scrubbing verified zero API keys or authorization headers persisted in logs or artifacts.

---

## 4. Corrected A/B/C Results & Inconsistency Resolution

### Discrepancy Resolution: Condition C Successes vs. First-Pass Successes
The preliminary report recorded **7 successes** and **6 first-pass successes** for Condition C.
- **Source of Truth:** Raw trajectory and evaluation records in `live_pilot_54m_1790862404.json`.
- **Finding:** Condition C achieved terminal `RELEASE` and passed hidden tests on **7 tasks**:
  `V1-CFG-01`, `V1-FEAT-01`, `V1-CROSS-01`, `V1-DEP-01`, `V1-FEAT-02`, `V1-BUG-01`, `V1-TST-01`.
- **First-Pass Accounting:** Exactly 6 tasks passed with `recovery_attempts = 0`. Exactly 1 task (`V1-CROSS-01`) reached `RELEASE` following a diagnosis and repair loop (`recovery_attempts = 1`).
- **Resolution:** By standard definition (`docs/17-evaluation-metrics.md`), **First-Pass Success** strictly requires zero recovery interventions. Therefore:
  - Total End-to-End Successes = **7 / 18 (38.89%)**
  - First-Pass Successes = **6 / 18 (33.33%)**
  - Recovery Successes = **1 / 1 (100.00%)**
  There is no numerical discrepancy; the distinction reflects the exact metric definition.

---

## 5. Metric Definitions & Summary Table

All metrics are calculated using explicit numerator and denominator pairs:

| Metric | Condition A | Condition B | Condition C | Definition / Denominator |
|---|---|---|---|---|
| **End-to-End Success Rate** | 12 / 18 = 66.67% | 4 / 18 = 22.22% | 7 / 18 = 38.89% | Reached `RELEASE` and passed hidden tests / total attempted |
| **First-Pass Success Rate** | 12 / 18 = 66.67% | 4 / 18 = 22.22% | 6 / 18 = 33.33% | Passed hidden tests with 0 recovery attempts / total attempted |
| **Recovery Success Rate** | N/A — no eligible cases | N/A — no eligible cases | 1 / 1 = 100.00% | Successful recoveries to `RELEASE` / total recovery entries |
| **Phase-Boundary Failure Rate** | N/A — no eligible cases | N/A — no eligible cases | N/A — no eligible cases | Undetected phase errors / total candidate transitions |
| **Regression Rate** | N/A — no eligible cases | N/A — no eligible cases | N/A — no eligible cases | Previously passing tests broken / total test runs |
| **Failure Rate** | 4 / 18 = 22.22% | 14 / 18 = 77.78% | 11 / 18 = 61.11% | Terminated in `FAILED` / total attempted |
| **Incomplete Rate** | 2 / 18 = 11.11% | 0 / 18 = 0.00% | 0 / 18 = 0.00% | Provider quota termination / total attempted |
| **False-Release Rate** | 0 / 12 = 0.00% | 0 / 4 = 0.00% | 0 / 7 = 0.00% | Hidden tests failed on candidate release / candidate releases |
| **Divergence Rate** | 0 / 18 = 0.00% | 0 / 18 = 0.00% | 0 / 18 = 0.00% | Disagreement between agent claim and evaluator / total attempted |
| **Provider Failure Rate** | 2 / 18 = 11.11% | 3 / 18 = 16.67% | 3 / 18 = 16.67% | Missions affected by provider 429 TPD / total attempted |
| **Engineering Failure Rate** | 4 / 18 = 22.22% | 11 / 18 = 61.11% | 8 / 18 = 44.44% | Code generation or task failures / total attempted |

---

## 6. Task-Level Paired Matrix

Because all 18 tasks were evaluated across all three conditions under identical commits and evaluator tests, the paired outcomes are structured as follows:

| Task ID | Category | Complexity | Condition A | Condition B | Condition C | Paired Classification |
|---|---|:---:|:---:|:---:|:---:|---|
| **V1-RUNFAIL-01** | runtime_failure | 1 | FAIL | FAIL | FAIL | All Failure |
| **V1-REGREC-02** | regression_recovery | 2 | **PASS** | FAIL | FAIL | A-Only Success |
| **V1-CFG-01** | config_change | 1 | FAIL | **PASS** | **PASS** | B & C Success (A Fail) |
| **V1-FEAT-01** | feature | 2 | **PASS** | FAIL | **PASS** | A & C Success (B Fail) |
| **V1-CROSS-01** | cross_phase_failure | 3 | **PASS** | **PASS** | **PASS (rec)** | All Success (C recovered) |
| **V1-DEP-01** | dependency_change | 2 | **PASS** | FAIL | **PASS** | A & C Success (B Fail) |
| **V1-VAL-01** | validation | 2 | **PASS** | FAIL | FAIL | A-Only Success |
| **V1-CROSS-02** | cross_phase_failure | 4 | **PASS** | FAIL | FAIL | A-Only Success |
| **V1-FEAT-02** | feature | 4 | **PASS** | FAIL | **PASS** | A & C Success (B Fail) |
| **V1-TST-02** | test_repair | 3 | **PASS** | FAIL | FAIL | A-Only Success |
| **V1-BUG-01** | bugfix | 1 | **PASS** | **PASS** | **PASS** | All Success |
| **V1-REGREC-01** | regression_recovery | 4 | **PASS** | FAIL | FAIL | A-Only Success |
| **V1-BUG-02** | bugfix | 2 | FAIL | **PASS** | FAIL | B-Only Success |
| **V1-TST-01** | test_repair | 1 | **PASS** | FAIL | **PASS** | A & C Success (B Fail) |
| **V1-VAL-02** | validation | 3 | FAIL | FAIL | FAIL | All Failure |
| **V1-DEPFAIL-01** | deployment_failure | 4 | *INCOMPLETE* | FAIL | FAIL | All Failure (A quota) |
| **V1-API-01** | api_modification | 4 | **PASS** | FAIL | FAIL | A-Only Success |
| **V1-BUG-03** | bugfix | 5 | *INCOMPLETE* | FAIL | FAIL | All Failure (A quota) |

### Paired Groupings Summary:
- **All-Success Cells (2 tasks):** `V1-CROSS-01`, `V1-BUG-01`
- **All-Failure Cells (4 tasks):** `V1-RUNFAIL-01`, `V1-VAL-02`, `V1-DEPFAIL-01`, `V1-BUG-03`
- **Condition A-Only Success (6 tasks):** `V1-REGREC-02`, `V1-VAL-01`, `V1-CROSS-02`, `V1-TST-02`, `V1-REGREC-01`, `V1-API-01`
- **Condition B-Only Success (1 task):** `V1-BUG-02`
- **Condition C-Only Success (0 tasks):** None
- **A & C Success, B Failure (4 tasks):** `V1-FEAT-01`, `V1-DEP-01`, `V1-FEAT-02`, `V1-TST-01`
- **B & C Success, A Failure (1 task):** `V1-CFG-01`
- **A & B Success, C Failure (0 tasks):** None

---

## 7. Failure Taxonomy & Root Causes

A total of **13 internal failure records** were captured in Condition C trajectories:
1. **Implementation Failures (8 records):** The underlying model (`openai/gpt-oss-120b`) failed strict JSON schema generation (`HTTP 400: Failed to generate JSON. Please adjust your prompt.`). Multi-turn agent prompts placed higher formatting demands on the model than single-agent instructions.
2. **Provider Failures (3 records):** Missions 16, 17, and 18 encountered Groq's daily limit of 200,000 Tokens Per Day (TPD), triggering provider backoff exhaustion.
3. **Deployment Failure (1 record):** Code failed deployment checks in `V1-DEPFAIL-01`.
4. **Recovery Failure (1 record):** Recovery was attempted on a task with multiple compounding syntax errors where the retry budget was consumed.

---

## 8. Provider / Infrastructure Contamination & Sensitivity Analysis

### Contamination Overview
During the execution of the final three scheduled tasks (`V1-DEPFAIL-01`, `V1-API-01`, `V1-BUG-03`), Groq's on-demand daily allowance of 200,000 tokens was exhausted (`Used 199,901 of 200,000`). This resulted in:
- 2 incomplete runs in Condition A (`INCOMPLETE_RUNTIMEERROR`).
- 3 provider failure records in Condition C.
- Immediate 429 rejections in Condition B.

### Sensitivity Analysis: Uncontaminated 15-Task Subset
To ensure that conclusions are not artifacts of end-of-run provider quota exhaustion, we evaluate the clean 15-task subset (`V1-RUNFAIL-01` through `V1-VAL-02`):

| Condition | Attempted | Successes | Failures | Incompletes | Clean Success Rate |
|---|:---:|:---:|:---:|:---:|:---:|
| **Condition A** | 15 | 11 | 4 | 0 | **11 / 15 = 73.33%** |
| **Condition B** | 15 | 4 | 11 | 0 | **4 / 15 = 26.67%** |
| **Condition C** | 15 | 7 | 8 | 0 | **7 / 15 = 46.67%** |

**Inference:** The relative performance distribution remains identical between the full 18-task campaign and the clean 15-task subset. Provider contamination did not alter the comparative ordering.

---

## 9. Recovery Mechanism Analysis

NEXUS's recovery system was exercised in **exactly one mission**:
- **Task:** `V1-CROSS-01` (Complexity 3, `cross_phase_failure`)
- **Trajectory:** Agent entered `IMPLEMENT` → failed test execution → transitioned to `DIAGNOSE` → formulated valid repair hypothesis → entered `REPAIR` → re-tested → successfully verified and transitioned to `RELEASE`.
- **Outcome:** Passed independent Docker hidden evaluation.
- **Limitation:** With a sample size of $N=1$, the recovery success rate ($1/1 = 100.00\%$) has zero statistical power. The task corpus generated insufficient recoverable failure opportunities to test anti-loop hypothesis tracking or Git rollback under live LLM execution.

---

## 10. Phase-Boundary & Regression Analysis

- **Phase-Boundary Failures:** Exactly 0 observed.
- **Regression Events:** Exactly 0 observed.
- **Rollbacks:** Exactly 0 observed.
- **False Releases:** Exactly 0 observed (0 divergence between agent claims and independent hidden test evaluation across all 23 candidate releases).

**Methodological Conclusion:** The absence of phase-boundary failures and rollbacks reflects **insufficient fault exposure in the task corpus** under this model, rather than definitive evidence that the state machine eliminates such risks.

---

## 11. Resource Usage & Efficiency

| Metric | Condition A | Condition B | Condition C | Campaign Total |
|---|:---:|:---:|:---:|:---:|
| **Logical LLM Calls** | 18 | 42 | 49 | **109** |
| **Prompt Tokens** | 7,936 | 27,757 | 44,285 | **79,978** |
| **Completion Tokens** | 14,970 | 28,039 | 31,063 | **74,072** |
| **Total Tokens** | 22,906 | 55,796 | 75,348 | **154,050** |
| **Estimated Cost (USD)** | $0.016509 | $0.038527 | $0.050668 | **$0.105704** |
| **Wall-Clock Time (s)** | 640.7s | 808.0s | 1,052.6s | **2,504.3s** (~41.7 min) |

Condition A proved significantly more resource-efficient than Conditions B and C, consuming only 14.9% of total campaign tokens and 16.5% of total LLM calls.

---

## 12. Threats to Validity

1. **Model Capability & Schema Compliance:** `openai/gpt-oss-120b` exhibited frequent JSON formatting failures on multi-turn role prompts, which disproportionately affected Condition C (8 implementation failures).
2. **Task Horizon & Granularity:** Most benchmark tasks were small-to-medium Python modules. For tasks that can be resolved in a single prompt context, single-agent generalists (Condition A) face lower compounding error rates than multi-agent pipelines.
3. **Recovery Sample Size:** A single recovery event ($N=1$) precludes generalizable claims regarding recovery superiority.
4. **Provider Quota Saturation:** Groq's daily 200k token limit affected the final 3 tasks of the campaign.

---

## 13. What the Experiment Establishes vs. What It Does NOT Establish

### What Is Established (Engineering Validation):
- The NEXUS state-machine runtime enforces deterministic transitions without bypassing evidence gates.
- Ephemeral Docker evaluation runs with zero leakage of hidden tests into agent workspaces.
- Real repository mutation, checkpoint tagging, and independent containerized scoring operate reliably under live LLM execution.
- Telemetry collection captures complete, secret-redacted token, cost, latency, and status records.

### What Is NOT Established (Research Claims):
- The data does **NOT** establish that NEXUS (Condition C) is more reliable than a single generalist agent (Condition A) on this task corpus.
- The data does **NOT** establish a statistically significant recovery advantage.
- The data does **NOT** validate anti-loop or Git rollback mechanisms under live conditions, as these were not triggered.

---

## 14. Final Hypothesis Assessment

The primary research hypothesis stated:
> *"As mission horizon and cross-phase dependencies increase, explicit lifecycle state, phase-specific responsibility, evidence-based transitions, and structured recovery will improve end-to-end reliability compared with generalist and loosely coordinated agent architectures."*

**Verdict: INCONCLUSIVE**

**Justification:**
1. **Lack of Separation:** Condition A achieved a higher end-to-end success rate (66.67%) than Condition C (38.89%) on the tested 18-task corpus.
2. **Identification Limits:** The core mechanisms intended to differentiate Condition C (phase-boundary failure detection, bounded diagnosis/repair loops, and rollback) were not sufficiently exercised by the task suite under live model conditions.
3. **Sample Size:** 18 tasks with 1 repetition provides descriptive feasibility data, but lacks the statistical power required to validate or refute the hypothesis.

---

## 15. Reproducibility & Research Phase Status

- **Code & Test Suite:** Full test suite passes (333/333 unit, integration, and security tests).
- **Frozen Seed:** Schedule generated with `seed=42`.
- **Raw Data Preserved:** [`benchmarks/results/live_pilot_54m_1790862404.json`](file:///C:/Users/user/Desktop/NEXUS/benchmarks/results/live_pilot_54m_1790862404.json).
- **Research Engine Frozen:** No further live LLM runs, benchmark alterations, or prompt tuning will be conducted. Development transitions immediately to the user-facing product and frontend layer.
