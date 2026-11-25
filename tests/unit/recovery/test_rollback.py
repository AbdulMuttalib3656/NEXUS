"""
Unit tests for Git checkpoint rollback and failure escalation (Phase 4).

Source: docs/23-git-workflow.md §8, §11, §12; docs/18-failure-recovery-specification.md §10
"""

from pathlib import Path

import pytest
from git import Repo

from app.controller.lifecycle import LifecycleRunner
from app.git.checkpoint import checkpoint_tag_name, create_checkpoint, mission_branch_name
from app.git.rollback import restore_checkpoint
from app.models.llm import LLMRequest, LLMResponse
from app.state_machine.runtime import (
    InMemoryMissionStore,
    MissionState,
    TransitionEvaluator,
)
from app.tools.base import ToolRegistry


@pytest.fixture
def git_repo(tmp_path: Path):
    repo_dir = tmp_path / "scratch_repo"
    repo_dir.mkdir()
    repo = Repo.init(repo_dir)

    # Initial file and commit on main
    file1 = repo_dir / "app.py"
    file1.write_text("print('initial clean state')", encoding="utf-8")
    repo.index.add(["app.py"])
    initial_commit = repo.index.commit("Initial commit on main")

    return str(repo_dir), initial_commit.hexsha


def test_rollback_restores_clean_checkpoint(git_repo):
    repo_path, starting_sha = git_repo
    mission_id = "m-git-rollback-01"

    # 1. Create checkpoint
    cp = create_checkpoint(repo_path, mission_id)
    assert cp.starting_sha == starting_sha

    repo = Repo(repo_path)
    assert repo.active_branch.name == mission_branch_name(mission_id)

    # 2. Simulate coder modifications and new commit
    bad_file = Path(repo_path) / "broken_code.py"
    bad_file.write_text("raise RuntimeError('broken')", encoding="utf-8")
    repo.index.add(["broken_code.py"])
    repo.index.commit("feat: broken commit")
    assert bad_file.exists()

    # 3. Perform rollback
    result = restore_checkpoint(repo_path, mission_id)
    assert result.restored_sha == starting_sha

    # 4. Verify workspace is restored to checkpoint
    assert not bad_file.exists()
    assert repo.head.commit.hexsha == starting_sha
    assert repo.active_branch.name == mission_branch_name(mission_id)


@pytest.mark.asyncio
async def test_controller_executes_rollback_on_budget_exhaustion(git_repo):
    repo_path, starting_sha = git_repo
    mission_id = "m-controller-rollback"

    # Precondition: checkpoint exists
    create_checkpoint(repo_path, mission_id)

    repo = Repo(repo_path)
    bad_file = Path(repo_path) / "bad.py"
    bad_file.write_text("x = 0", encoding="utf-8")
    repo.index.add(["bad.py"])
    repo.index.commit("bad commit")
    assert bad_file.exists()

    store = InMemoryMissionStore()
    mission = store.create(mission_id, ["c1"])
    evaluator = TransitionEvaluator(store, max_recovery_attempts=1)
    tools = ToolRegistry()

    # Stub that immediately fails tests and repair
    class FailsAllProvider:
        async def complete(self, request: LLMRequest) -> LLMResponse:
            sys_msg = next((m.content for m in request.messages if m.role == "system"), "")
            if "Planner" in sys_msg:
                return LLMResponse(structured_output={"plan_steps": [{"id": "s1", "description": "p", "maps_to_criteria": ["c1"]}]})
            if "Coder" in sys_msg:
                return LLMResponse(structured_output={"changes_summary": "c", "files_touched": ["bad.py"], "commit_message": "cm", "diff": "+bad"})
            if "Tester" in sys_msg:
                return LLMResponse(structured_output={"tests_written_or_used": ["t"], "test_command": "pytest", "passed_count": 0, "failed_count": 1})
            if "Debugger" in sys_msg:
                user_msg = next((m.content for m in request.messages if m.role == "user"), "")
                if '"state_name": "DIAGNOSE"' in user_msg:
                    return LLMResponse(structured_output={"root_cause_hypothesis": "hypo 1", "confidence": "high", "evidence_used": []})
                else:
                    return LLMResponse(structured_output={"patch_summary": "fix", "commit_message": "fix", "diff": "+fix", "originating_test_passed": False})
            return LLMResponse(content="ok")

    runner = LifecycleRunner(evaluator, tools, FailsAllProvider(), repo_path=repo_path)

    # PLAN -> IMPLEMENT -> TEST
    await runner.run_step(mission_id)
    await runner.run_step(mission_id)

    # TEST -> DIAGNOSE (recovery attempt 1)
    await runner.run_step(mission_id)
    # DIAGNOSE -> REPAIR
    await runner.run_step(mission_id)

    # REPAIR fails -> budget exhausted -> ROLLBACK!
    m, _ = await runner.run_step(mission_id)
    assert m.state is MissionState.ROLLBACK

    # Verify bad.py was removed by the controller's rollback execution!
    assert not bad_file.exists()
    assert repo.head.commit.hexsha == starting_sha


@pytest.mark.asyncio
async def test_rollback_failure_escalates_to_failed(git_repo):
    repo_path, starting_sha = git_repo
    mission_id = "m-rollback-fails"

    create_checkpoint(repo_path, mission_id)
    repo = Repo(repo_path)

    # Intentionally delete the checkpoint tag so restore_checkpoint fails
    tag_name = checkpoint_tag_name(mission_id)
    repo.delete_tag(tag_name)

    store = InMemoryMissionStore()
    mission = store.create(mission_id, ["c1"])
    evaluator = TransitionEvaluator(store, max_recovery_attempts=1)
    tools = ToolRegistry()

    class FailsAllProvider:
        async def complete(self, request: LLMRequest) -> LLMResponse:
            sys_msg = next((m.content for m in request.messages if m.role == "system"), "")
            if "Planner" in sys_msg:
                return LLMResponse(structured_output={"plan_steps": [{"id": "s1", "description": "p", "maps_to_criteria": ["c1"]}]})
            if "Coder" in sys_msg:
                return LLMResponse(structured_output={"changes_summary": "c", "files_touched": ["b.py"], "commit_message": "cm", "diff": "+b"})
            if "Tester" in sys_msg:
                return LLMResponse(structured_output={"tests_written_or_used": ["t"], "test_command": "pytest", "passed_count": 0, "failed_count": 1})
            if "Debugger" in sys_msg:
                user_msg = next((m.content for m in request.messages if m.role == "user"), "")
                if '"state_name": "DIAGNOSE"' in user_msg:
                    return LLMResponse(structured_output={"root_cause_hypothesis": "hypo", "confidence": "high", "evidence_used": []})
                else:
                    return LLMResponse(structured_output={"patch_summary": "fix", "commit_message": "fix", "diff": "+fix", "originating_test_passed": False})
            return LLMResponse(content="ok")

    runner = LifecycleRunner(evaluator, tools, FailsAllProvider(), repo_path=repo_path)

    await runner.run_step(mission_id)
    await runner.run_step(mission_id)
    await runner.run_step(mission_id)
    await runner.run_step(mission_id)

    # REPAIR fails -> attempts rollback -> tag missing -> RollbackError -> escalates to FAILED!
    m, _ = await runner.run_step(mission_id)
    assert m.state is MissionState.FAILED
    assert m.terminal is True
    assert any(f.category.value == "rollback" for f in runner.failures)
