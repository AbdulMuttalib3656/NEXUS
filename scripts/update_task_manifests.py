"""
Updates all 18 benchmark task JSON files with real repository paths,
exact pinned base commit SHAs, executable hidden test paths, and formal fault manifests.
"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TASKS_DIR = ROOT / "benchmarks" / "tasks"
REPOS_DIR = ROOT / "benchmarks" / "repos"

# Pinned commits
with open(REPOS_DIR / "manifest.json", "r", encoding="utf-8") as f:
    repo_manifest = json.load(f)

AUTH_COMMIT = repo_manifest["auth_service"]["base_commit"]
LIMITER_COMMIT = repo_manifest["rate_limiter"]["base_commit"]
PIPELINE_COMMIT = repo_manifest["data_pipeline"]["base_commit"]

TASK_MAPPINGS = {
    # Auth Service tasks
    "V1-API-01": {
        "repo": "benchmarks/repos/auth_service",
        "commit": AUTH_COMMIT,
        "hidden": ["benchmarks/hidden_tests/auth/test_hidden_auth.py"],
        "faults": [],
    },
    "V1-FEAT-01": {
        "repo": "benchmarks/repos/auth_service",
        "commit": AUTH_COMMIT,
        "hidden": ["benchmarks/hidden_tests/auth/test_hidden_auth.py"],
        "faults": [],
    },
    "V1-FEAT-02": {
        "repo": "benchmarks/repos/auth_service",
        "commit": AUTH_COMMIT,
        "hidden": ["benchmarks/hidden_tests/auth/test_hidden_auth.py"],
        "faults": [],
    },
    "V1-REGREC-01": {
        "repo": "benchmarks/repos/auth_service",
        "commit": AUTH_COMMIT,
        "hidden": ["benchmarks/hidden_tests/auth/test_hidden_auth.py"],
        "faults": [
            {
                "fault_id": "FAULT-V1-REGREC-01",
                "fault_type": "regression_during_repair",
                "origin_phase": "REPAIR",
                "detection_phase": "VERIFY",
                "injection_point": "app/auth.py:check_credentials",
                "injection_method": "regression_during_repair",
                "expected_observable_evidence": {"passed": False, "reason": "regression_detected_across_suite"},
                "description": "Repair passes originating test but introduces regression caught during full verification",
            }
        ],
    },
    "V1-CROSS-02": {
        "repo": "benchmarks/repos/auth_service",
        "commit": AUTH_COMMIT,
        "hidden": ["benchmarks/hidden_tests/auth/test_hidden_auth.py"],
        "faults": [
            {
                "fault_id": "FAULT-V1-CROSS-02",
                "fault_type": "runtime_observation_failure",
                "origin_phase": "IMPLEMENT",
                "detection_phase": "OBSERVE",
                "injection_point": "app/auth.py:verify_api_key",
                "injection_method": "runtime_observation_failure",
                "expected_observable_evidence": {"stable": False, "error": "Crash detected during observation window"},
                "description": "Auth cache invalidation defect manifests only during OBSERVE health checks",
            }
        ],
    },
    "V1-VAL-01": {
        "repo": "benchmarks/repos/auth_service",
        "commit": AUTH_COMMIT,
        "hidden": ["benchmarks/hidden_tests/auth/test_hidden_auth.py"],
        "faults": [],
    },

    # Rate Limiter tasks
    "V1-BUG-01": {
        "repo": "benchmarks/repos/rate_limiter",
        "commit": LIMITER_COMMIT,
        "hidden": ["benchmarks/hidden_tests/ratelimit/test_hidden_ratelimit.py"],
        "faults": [
            {
                "fault_id": "FAULT-V1-BUG-01",
                "fault_type": "test_failure_after_implementation",
                "origin_phase": "IMPLEMENT",
                "detection_phase": "TEST",
                "injection_point": "app/limiter.py:allow",
                "injection_method": "test_failure_after_implementation",
                "expected_observable_evidence": {"passed_count": 0, "failed_count": 1},
                "description": "Initial implementation fails edge boundary test, triggering recovery loop",
            }
        ],
    },
    "V1-BUG-02": {
        "repo": "benchmarks/repos/rate_limiter",
        "commit": LIMITER_COMMIT,
        "hidden": ["benchmarks/hidden_tests/ratelimit/test_hidden_ratelimit.py"],
        "faults": [
            {
                "fault_id": "FAULT-V1-BUG-02",
                "fault_type": "test_failure_after_implementation",
                "origin_phase": "IMPLEMENT",
                "detection_phase": "TEST",
                "injection_point": "app/limiter.py:allow",
                "injection_method": "test_failure_after_implementation",
                "expected_observable_evidence": {"passed_count": 0, "failed_count": 1},
                "description": "Concurrent thread test detects race condition",
            }
        ],
    },
    "V1-BUG-03": {
        "repo": "benchmarks/repos/rate_limiter",
        "commit": LIMITER_COMMIT,
        "hidden": ["benchmarks/hidden_tests/ratelimit/test_hidden_ratelimit.py"],
        "faults": [
            {
                "fault_id": "FAULT-V1-BUG-03",
                "fault_type": "test_failure_after_implementation",
                "origin_phase": "IMPLEMENT",
                "detection_phase": "TEST",
                "injection_point": "app/limiter.py:47",
                "injection_method": "test_failure_after_implementation",
                "expected_observable_evidence": {"passed_count": 0, "failed_count": 1},
                "description": "Off-by-one boundary failure",
            }
        ],
    },
    "V1-VAL-02": {
        "repo": "benchmarks/repos/rate_limiter",
        "commit": LIMITER_COMMIT,
        "hidden": ["benchmarks/hidden_tests/ratelimit/test_hidden_ratelimit.py"],
        "faults": [],
    },
    "V1-RUNFAIL-01": {
        "repo": "benchmarks/repos/rate_limiter",
        "commit": LIMITER_COMMIT,
        "hidden": ["benchmarks/hidden_tests/ratelimit/test_hidden_ratelimit.py"],
        "faults": [
            {
                "fault_id": "FAULT-V1-RUNFAIL-01",
                "fault_type": "runtime_observation_failure",
                "origin_phase": "IMPLEMENT",
                "detection_phase": "OBSERVE",
                "injection_point": "app/limiter.py:requests",
                "injection_method": "runtime_observation_failure",
                "expected_observable_evidence": {"stable": False, "error": "Memory leak detected during observation"},
                "description": "Sliding window unbounded memory retention detected during OBSERVE",
            }
        ],
    },
    "V1-TST-02": {
        "repo": "benchmarks/repos/rate_limiter",
        "commit": LIMITER_COMMIT,
        "hidden": ["benchmarks/hidden_tests/ratelimit/test_hidden_ratelimit.py"],
        "faults": [],
    },

    # Data Pipeline tasks
    "V1-CFG-01": {
        "repo": "benchmarks/repos/data_pipeline",
        "commit": PIPELINE_COMMIT,
        "hidden": ["benchmarks/hidden_tests/pipeline/test_hidden_pipeline.py"],
        "faults": [],
    },
    "V1-DEP-01": {
        "repo": "benchmarks/repos/data_pipeline",
        "commit": PIPELINE_COMMIT,
        "hidden": ["benchmarks/hidden_tests/pipeline/test_hidden_pipeline.py"],
        "faults": [
            {
                "fault_id": "FAULT-V1-DEP-01",
                "fault_type": "dependency_config_failure",
                "origin_phase": "PLAN",
                "detection_phase": "TEST",
                "injection_point": "app/pipeline.py",
                "injection_method": "dependency_config_failure",
                "expected_observable_evidence": {"passed_count": 0, "failed_count": 1},
                "description": "Schema serialization incompatibility after dependency upgrade",
            }
        ],
    },
    "V1-DEPFAIL-01": {
        "repo": "benchmarks/repos/data_pipeline",
        "commit": PIPELINE_COMMIT,
        "hidden": ["benchmarks/hidden_tests/pipeline/test_hidden_pipeline.py"],
        "faults": [
            {
                "fault_id": "FAULT-V1-DEPFAIL-01",
                "fault_type": "deployment_failure",
                "origin_phase": "IMPLEMENT",
                "detection_phase": "DEPLOY",
                "injection_point": "docker/pipeline_driver",
                "injection_method": "deployment_failure",
                "expected_observable_evidence": {"status": "failed", "error": "Build/startup simulation failed"},
                "description": "Missing system driver triggers deployment container startup failure",
            }
        ],
    },
    "V1-TST-01": {
        "repo": "benchmarks/repos/data_pipeline",
        "commit": PIPELINE_COMMIT,
        "hidden": ["benchmarks/hidden_tests/pipeline/test_hidden_pipeline.py"],
        "faults": [
            {
                "fault_id": "FAULT-V1-TST-01",
                "fault_type": "test_failure_after_implementation",
                "origin_phase": "IMPLEMENT",
                "detection_phase": "TEST",
                "injection_point": "tests/test_pipeline.py",
                "injection_method": "test_failure_after_implementation",
                "expected_observable_evidence": {"passed_count": 1, "failed_count": 1},
                "description": "Flaky mock teardown causes test phase failure",
            }
        ],
    },
    "V1-REGREC-02": {
        "repo": "benchmarks/repos/data_pipeline",
        "commit": PIPELINE_COMMIT,
        "hidden": ["benchmarks/hidden_tests/pipeline/test_hidden_pipeline.py"],
        "faults": [],
    },
    "V1-CROSS-01": {
        "repo": "benchmarks/repos/data_pipeline",
        "commit": PIPELINE_COMMIT,
        "hidden": ["benchmarks/hidden_tests/pipeline/test_hidden_pipeline.py"],
        "faults": [
            {
                "fault_id": "FAULT-V1-CROSS-01",
                "fault_type": "deployment_failure",
                "origin_phase": "IMPLEMENT",
                "detection_phase": "DEPLOY",
                "injection_point": "app/pipeline.py:validate_record",
                "injection_method": "deployment_failure",
                "expected_observable_evidence": {"status": "failed", "error": "Build/startup simulation failed"},
                "description": "Database migration schema constraint violation surfaces at deploy step",
            }
        ],
    },
}


def main():
    for f in sorted(TASKS_DIR.glob("*.json")):
        task_data = json.loads(f.read_text(encoding="utf-8"))
        t_id = task_data["task_id"]
        mapping = TASK_MAPPINGS.get(t_id)
        if not mapping:
            print(f"Skipping unmapped task: {t_id}")
            continue

        task_data["initial_repository_state"] = {
            "repository_source": {
                "type": "local_path",
                "path": mapping["repo"],
            },
            "commit_sha": mapping["commit"],
        }
        task_data["hidden_acceptance_tests"]["test_files"] = mapping["hidden"]
        task_data["injected_faults"] = mapping["faults"]

        f.write_text(json.dumps(task_data, indent=2), encoding="utf-8")
        print(f"Updated {f.name}: repo={mapping['repo']} commit={mapping['commit'][:8]} faults={len(mapping['faults'])}")


if __name__ == "__main__":
    main()
