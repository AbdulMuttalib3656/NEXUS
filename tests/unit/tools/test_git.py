"""Unit tests for GitTool."""

from pathlib import Path

import pytest
from git import Repo

from app.models.tool import EvidenceKind, ToolInput
from app.tools.git import GitTool, _forbidden_check


def test_forbidden_check():
    assert _forbidden_check("push") is True
    assert _forbidden_check("force-push") is True
    assert _forbidden_check("force_push") is True
    assert _forbidden_check("rebase") is True
    assert _forbidden_check("log") is False
    assert _forbidden_check("commit") is False


@pytest.mark.asyncio
async def test_git_forbidden_operation():
    tool = GitTool()
    inp = ToolInput(
        arguments={"operation": "push", "repo_path": "/some/path"},
        requesting_agent="coder",
        mission_id="m-1",
    )
    res = await tool.execute(inp)
    assert res.success is False
    assert "forbidden" in res.error.lower()
    assert res.evidence.kind == EvidenceKind.PERMISSION_DENIED


@pytest.mark.asyncio
async def test_git_missing_repo_path():
    tool = GitTool()
    inp = ToolInput(
        arguments={"operation": "log"},
        requesting_agent="coder",
        mission_id="m-1",
    )
    res = await tool.execute(inp)
    assert res.success is False
    assert "repo_path is required" in res.error


@pytest.mark.asyncio
async def test_git_operations_lifecycle(tmp_path: Path):
    # Initialize a clean git repo
    repo = Repo.init(tmp_path)
    tool = GitTool()
    repo_path = str(tmp_path)

    # Initial status
    status_inp = ToolInput(
        arguments={"operation": "status", "repo_path": repo_path},
        requesting_agent="coder",
        mission_id="m-1",
    )
    res_status = await tool.execute(status_inp)
    assert res_status.success is True
    assert res_status.result["is_dirty"] is False

    # Create a file
    (tmp_path / "README.md").write_text("# Test Repo\n")

    # Status shows untracked
    res_status2 = await tool.execute(status_inp)
    assert res_status2.success is True
    assert "README.md" in res_status2.result["untracked_files"]

    # Commit the file
    commit_inp = ToolInput(
        arguments={"operation": "commit", "repo_path": repo_path, "message": "Initial commit"},
        requesting_agent="coder",
        mission_id="m-1",
    )
    res_commit = await tool.execute(commit_inp)
    assert res_commit.success is True
    assert res_commit.evidence.kind == EvidenceKind.GIT_COMMIT
    assert res_commit.result["message"] == "Initial commit"

    # Git log
    log_inp = ToolInput(
        arguments={"operation": "log", "repo_path": repo_path},
        requesting_agent="coder",
        mission_id="m-1",
    )
    res_log = await tool.execute(log_inp)
    assert res_log.success is True
    assert len(res_log.result["commits"]) == 1
    assert res_log.result["commits"][0]["sha"] == res_commit.result["sha"]

    # Git show
    show_inp = ToolInput(
        arguments={"operation": "show", "repo_path": repo_path, "ref": "HEAD"},
        requesting_agent="coder",
        mission_id="m-1",
    )
    res_show = await tool.execute(show_inp)
    assert res_show.success is True

    # Git diff
    diff_inp = ToolInput(
        arguments={"operation": "diff", "repo_path": repo_path},
        requesting_agent="coder",
        mission_id="m-1",
    )
    res_diff = await tool.execute(diff_inp)
    assert res_diff.success is True
