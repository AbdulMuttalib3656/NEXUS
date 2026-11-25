"""Integration tests for GitTool."""

from pathlib import Path

import pytest
from git import Repo

from app.models.tool import ToolInput
from app.tools.git import GitTool


@pytest.mark.asyncio
async def test_git_tool_integration_multiple_commits(tmp_path: Path):
    repo = Repo.init(tmp_path)
    repo_path = str(tmp_path)
    tool = GitTool()

    # Create file 1
    (tmp_path / "file1.txt").write_text("initial version\n")
    c1 = await tool.execute(
        ToolInput(
            arguments={"operation": "commit", "repo_path": repo_path, "message": "feat: add file1"},
            requesting_agent="coder",
            mission_id="m-git-int",
        )
    )
    assert c1.success is True
    sha1 = c1.result["sha"]

    # Modify file 1 and create file 2
    (tmp_path / "file1.txt").write_text("updated version\n")
    (tmp_path / "file2.txt").write_text("second file\n")
    c2 = await tool.execute(
        ToolInput(
            arguments={"operation": "commit", "repo_path": repo_path, "message": "feat: update file1 and add file2"},
            requesting_agent="coder",
            mission_id="m-git-int",
        )
    )
    assert c2.success is True
    sha2 = c2.result["sha"]

    # Check git log
    log_res = await tool.execute(
        ToolInput(
            arguments={"operation": "log", "repo_path": repo_path, "max_count": 10},
            requesting_agent="coder",
            mission_id="m-git-int",
        )
    )
    assert log_res.success is True
    assert len(log_res.result["commits"]) == 2
    assert log_res.result["commits"][0]["sha"] == sha2
    assert log_res.result["commits"][1]["sha"] == sha1

    # Check diff between commits
    diff_res = await tool.execute(
        ToolInput(
            arguments={"operation": "diff", "repo_path": repo_path, "ref_a": sha1, "ref_b": sha2},
            requesting_agent="coder",
            mission_id="m-git-int",
        )
    )
    assert diff_res.success is True
    assert "file1.txt" in diff_res.result["diff"]
    assert "file2.txt" in diff_res.result["diff"]
