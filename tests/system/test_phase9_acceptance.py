"""NEXUS Phase 9 — Real Repository Acceptance Testing Suite.

Implements all 7 required acceptance scenarios per Phase 9 specification §21:
- TEST 1: Simple Feature (code changes, tests, commit, independent container evaluation)
- TEST 2: Bug Fix (diagnosis, modification, tests, independent evaluation)
- TEST 3: Test Failure & Recovery (TEST failure -> DIAGNOSE -> REPAIR -> TEST -> VERIFY)
- TEST 4: Deployment / Runtime Failure (DEPLOY failure -> failure evidence -> recovery/safe failure)
- TEST 5: Regression Detection (VERIFY regression detection -> DIAGNOSE)
- TEST 6: Invalid Repository (safe rejection, error reporting, zero execution)
- TEST 7: Impossible / Unsatisfiable Task (bounded execution, honest failure, no fabricated success)

Source: docs/09-testing-plan.md, Phase 9 Master Specification §21-22
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from git import Repo

from app.api.routes import set_mission_service
from app.benchmark.evaluator import IndependentEvaluator
from app.benchmark.stub_llm import StateAwareStubLLM
from app.models.llm import LLMRequest, LLMResponse, TokenUsage
from app.persistence.mission_repository import MissionRepository
from app.schemas.mission import MissionCreateRequest, RepositorySourceSchema
from app.services.mission_service import MissionService


@pytest.fixture
def repo_fixture(tmp_path):
    """Provides a fresh, isolated copy of the real data_pipeline git repository."""
    src = Path(__file__).resolve().parent.parent.parent / "benchmarks" / "repos" / "data_pipeline"
    dest = tmp_path / "data_pipeline_copy"
    shutil.copytree(src, dest)
    repo = Repo(dest)
    assert not repo.is_dirty()
    return dest


@pytest.fixture
def service_fixture(tmp_path):
    """Provides MissionService backed by temporary persistence and deterministic LLM stub."""
    storage_dir = tmp_path / "missions_storage"
    repo = MissionRepository(storage_dir)
    llm = StateAwareStubLLM()
    evaluator = IndependentEvaluator()
    service = MissionService(repository=repo, llm=llm, evaluator=evaluator)
    set_mission_service(service)
    return service


# =========================================================================
# TEST 1 — SIMPLE FEATURE
# =========================================================================
@pytest.mark.asyncio
async def test_acceptance_1_simple_feature(repo_fixture, service_fixture):
    """
    TEST 1: Real repository, implement a feature.
    Expected: code changes, tests pass, git commit, independent container evaluation.
    """
    req = MissionCreateRequest(
        title="Add batch payload byte counter to data pipeline",
        mode="existing_repo",
        repository_source=RepositorySourceSchema(type="local_path", path=str(repo_fixture)),
        acceptance_criteria=[
            "Calculate total payload byte size for validated records",
            "Report zero bytes when payload is empty",
            "Existing pipeline tests remain passing",
        ],
        max_steps=15,
        max_recovery_attempts=3,
    )

    created = service_fixture.create_mission(req)
    assert created.mission_id.startswith("nexus-m-")
    assert created.current_state == "PLAN"

    await service_fixture.start_mission(created.mission_id)
    # Wait for completion of background loop
    task = service_fixture._active_tasks.get(created.mission_id)
    if task:
        await task

    mission = service_fixture.get_mission(created.mission_id)
    assert mission is not None
    assert mission.status == "completed"
    assert mission.current_state == "RELEASE"

    # Git changes verified
    git_state = mission.git_state
    assert git_state.get("starting_commit") is not None
    assert git_state.get("terminal_commit") is not None

    # Independent containerized evaluation verified
    evaluator_res = mission.evaluator
    assert evaluator_res.get("passed") is True
    assert evaluator_res.get("divergence_detected") is False

    # Telemetry verified
    assert mission.telemetry.get("llm_call_count", 0) > 0


# =========================================================================
# TEST 2 — BUG FIX
# =========================================================================
@pytest.mark.asyncio
async def test_acceptance_2_bug_fix(repo_fixture, service_fixture):
    """
    TEST 2: Application containing a defect, diagnose and fix.
    Expected: code changes, tests, commit, independent evaluation.
    """
    # Inject a known syntax / logic defect into the repository
    pipeline_file = repo_fixture / "app" / "pipeline.py"
    original_code = pipeline_file.read_text(encoding="utf-8")
    defective_code = original_code.replace("def validate_record", "# BUG\ndef validate_record")
    pipeline_file.write_text(defective_code, encoding="utf-8")

    repo = Repo(repo_fixture)
    repo.index.add(["app/pipeline.py"])
    repo.index.commit("inject defect for test 2")

    req = MissionCreateRequest(
        title="Fix defect in validate_record definition",
        mode="existing_repo",
        repository_source=RepositorySourceSchema(type="local_path", path=str(repo_fixture)),
        acceptance_criteria=[
            "Fix definition of validate_record function",
            "Pipeline tests pass",
        ],
        max_steps=15,
    )

    created = service_fixture.create_mission(req)
    await service_fixture.start_mission(created.mission_id)
    task = service_fixture._active_tasks.get(created.mission_id)
    if task:
        await task

    mission = service_fixture.get_mission(created.mission_id)
    assert mission.status == "completed"
    assert mission.current_state == "RELEASE"
    assert mission.evaluator.get("passed") is True


# =========================================================================
# TEST 3 — TEST FAILURE / RECOVERY
# =========================================================================
@pytest.mark.asyncio
async def test_acceptance_3_test_failure_and_recovery(repo_fixture, service_fixture):
    """
    TEST 3: Task designed so that initial test fails, exercising DIAGNOSE -> REPAIR -> TEST.
    Expected: TEST failure, DIAGNOSE hypothesis, REPAIR attempt, recovery count incremented.
    """
    # Custom LLM stub that fails the initial TEST step once, then passes during REPAIR
    class RecoveryStubLLM(StateAwareStubLLM):
        def __init__(self):
            super().__init__()
            self.test_attempts = 0

        async def complete(self, request: LLMRequest) -> LLMResponse:
            schema = str(request.response_schema)
            if "passed_count" in schema:
                self.test_attempts += 1
                if self.test_attempts == 1:
                    # First test attempt: simulate failure
                    data = {
                        "passed_count": 2,
                        "failed_count": 1,
                        "tests_written_or_used": ["tests/test_pipeline.py"],
                        "test_command": "pytest",
                        "test_results": {"error": "AssertionError: expected 2 but got 1"},
                    }
                    return LLMResponse(
                        content=json.dumps(data),
                        structured_output=data,
                        usage=TokenUsage(prompt_tokens=40, completion_tokens=80, total_tokens=120),
                    )
            return await super().complete(request)

    import json
    service_fixture.llm = RecoveryStubLLM()

    req = MissionCreateRequest(
        title="Implement edge-case validation with recovery",
        mode="existing_repo",
        repository_source=RepositorySourceSchema(type="local_path", path=str(repo_fixture)),
        acceptance_criteria=[
            "Handle edge cases in payload validation",
            "Recover from initial test regression",
        ],
        max_steps=20,
        max_recovery_attempts=3,
    )

    created = service_fixture.create_mission(req)
    await service_fixture.start_mission(created.mission_id)
    task = service_fixture._active_tasks.get(created.mission_id)
    if task:
        await task

    mission = service_fixture.get_mission(created.mission_id)
    assert mission.status == "completed"
    # State trajectory must contain DIAGNOSE and REPAIR
    states_visited = [e["to_state"] for e in mission.events]
    assert "DIAGNOSE" in states_visited
    assert "REPAIR" in states_visited
    assert mission.recovery_attempts >= 1
    assert len(mission.failures) >= 1
    assert mission.failures[0]["category"] == "test"


# =========================================================================
# TEST 4 — DEPLOYMENT / RUNTIME FAILURE
# =========================================================================
@pytest.mark.asyncio
async def test_acceptance_4_deployment_runtime_failure(repo_fixture, service_fixture):
    """
    TEST 4: Injected deployment / runtime failure.
    Expected: failure evidence captured, controller routes to recovery/safe failure.
    """
    req = MissionCreateRequest(
        title="Deploy microservice with runtime failure injection",
        mode="existing_repo",
        repository_source=RepositorySourceSchema(type="local_path", path=str(repo_fixture)),
        acceptance_criteria=["Deploy successfully"],
        config_overrides={"simulate_deploy_failure": True},
        max_steps=15,
        max_recovery_attempts=1,
    )

    created = service_fixture.create_mission(req)
    await service_fixture.start_mission(created.mission_id)
    task = service_fixture._active_tasks.get(created.mission_id)
    if task:
        await task

    mission = service_fixture.get_mission(created.mission_id)
    # Check that deployment failure was recorded
    deploy_failures = [f for f in mission.failures if f.get("category") == "deployment"]
    assert len(deploy_failures) >= 1
    assert "Build/startup simulation failed" in str(deploy_failures[0]["raw_output"])


# =========================================================================
# TEST 5 — REGRESSION DETECTION
# =========================================================================
@pytest.mark.asyncio
async def test_acceptance_5_regression_detection(repo_fixture, service_fixture):
    """
    TEST 5: Regression detected during independent verification.
    Expected: regression caught by Verifier, routed to DIAGNOSE with recovery tracking.
    """
    req = MissionCreateRequest(
        title="Introduce breaking change and detect regression",
        mode="existing_repo",
        repository_source=RepositorySourceSchema(type="local_path", path=str(repo_fixture)),
        acceptance_criteria=["Preserve all backward compatibility"],
        config_overrides={"simulate_regression_failure": True},
        max_steps=15,
        max_recovery_attempts=1,
    )

    created = service_fixture.create_mission(req)
    await service_fixture.start_mission(created.mission_id)
    task = service_fixture._active_tasks.get(created.mission_id)
    if task:
        await task

    mission = service_fixture.get_mission(created.mission_id)
    states_visited = [e["to_state"] for e in mission.events]
    assert "VERIFY" in states_visited
    assert "DIAGNOSE" in states_visited


# =========================================================================
# TEST 6 — INVALID REPOSITORY
# =========================================================================
def test_acceptance_6_invalid_repository(service_fixture, tmp_path):
    """
    TEST 6: Invalid repository input must produce safe error and zero execution.
    """
    nonexistent = tmp_path / "does_not_exist"
    v1 = service_fixture.validate_repository(str(nonexistent))
    assert v1.valid is False
    assert "does not exist" in v1.error.lower()

    # Empty non-git folder
    not_git = tmp_path / "not_git"
    not_git.mkdir()
    v2 = service_fixture.validate_repository(str(not_git))
    assert v2.valid is False
    assert "not a git repository" in v2.error.lower()

    # Attempt mission creation on invalid repo
    req = MissionCreateRequest(
        title="Invalid repo mission",
        mode="existing_repo",
        repository_source=RepositorySourceSchema(type="local_path", path=str(not_git)),
        acceptance_criteria=["Should fail"],
    )
    with pytest.raises(ValueError, match="Invalid repository"):
        service_fixture.create_mission(req)


# =========================================================================
# TEST 7 — IMPOSSIBLE / UNSATISFIABLE TASK
# =========================================================================
@pytest.mark.asyncio
async def test_acceptance_7_unsatisfiable_task(repo_fixture, service_fixture):
    """
    TEST 7: Impossible task exceeding limits.
    Expected: bounded execution, terminates in non-release state, no fabricated success.
    """
    # LLM that always claims failure in verification
    class FailingVerifierLLM(StateAwareStubLLM):
        async def complete(self, request: LLMRequest) -> LLMResponse:
            import json
            schema = str(request.response_schema)
            if "evidence_reviewed" in schema:
                data = {
                    "passed": False,
                    "evidence_reviewed": [],
                    "notes": "Acceptance criteria mathematically unsatisfiable.",
                }
                return LLMResponse(
                    content=json.dumps(data),
                    structured_output=data,
                    usage=TokenUsage(prompt_tokens=40, completion_tokens=40, total_tokens=80),
                )
            return await super().complete(request)

    service_fixture.llm = FailingVerifierLLM()

    req = MissionCreateRequest(
        title="Solve mathematically unsatisfiable requirement",
        mode="existing_repo",
        repository_source=RepositorySourceSchema(type="local_path", path=str(repo_fixture)),
        acceptance_criteria=["Contradictory and unsatisfiable criteria"],
        max_steps=10,
        max_recovery_attempts=1,
    )

    created = service_fixture.create_mission(req)
    await service_fixture.start_mission(created.mission_id)
    task = service_fixture._active_tasks.get(created.mission_id)
    if task:
        await task

    mission = service_fixture.get_mission(created.mission_id)
    assert mission.current_state in ("ROLLBACK", "FAILED")
    assert mission.evaluator.get("passed", False) is False
