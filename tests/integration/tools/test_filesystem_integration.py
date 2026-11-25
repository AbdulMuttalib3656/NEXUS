"""Integration tests for FilesystemTool."""

from pathlib import Path

import pytest

from app.models.tool import ToolInput
from app.tools.filesystem import FilesystemTool


@pytest.mark.asyncio
async def test_filesystem_integration_full_lifecycle(tmp_path: Path):
    workspace = tmp_path / "mission_ws"
    workspace.mkdir()
    ws_str = str(workspace)

    tool = FilesystemTool()

    # 1. Write file in nested subdirectory
    write_inp = ToolInput(
        arguments={
            "operation": "write",
            "path": "src/module/app.py",
            "content": "def main():\n    return 42\n",
            "workspace_root": ws_str,
        },
        requesting_agent="coder",
        mission_id="mission-int-1",
    )
    res_write = await tool.execute(write_inp)
    assert res_write.success is True
    assert (workspace / "src/module/app.py").exists()

    # 2. List the created directory
    list_inp = ToolInput(
        arguments={
            "operation": "list",
            "path": "src/module",
            "workspace_root": ws_str,
        },
        requesting_agent="coder",
        mission_id="mission-int-1",
    )
    res_list = await tool.execute(list_inp)
    assert res_list.success is True
    assert len(res_list.result["entries"]) == 1
    assert res_list.result["entries"][0]["name"] == "app.py"

    # 3. Read back the content
    read_inp = ToolInput(
        arguments={
            "operation": "read",
            "path": "src/module/app.py",
            "workspace_root": ws_str,
        },
        requesting_agent="coder",
        mission_id="mission-int-1",
    )
    res_read = await tool.execute(read_inp)
    assert res_read.success is True
    assert "def main():" in res_read.result["content"]

    # 4. Attempt path traversal write outside workspace
    evil_write = ToolInput(
        arguments={
            "operation": "write",
            "path": "../evil.txt",
            "content": "malicious",
            "workspace_root": ws_str,
        },
        requesting_agent="coder",
        mission_id="mission-int-1",
    )
    res_evil = await tool.execute(evil_write)
    assert res_evil.success is False
    assert "Path traversal rejected" in res_evil.error
    assert not (tmp_path / "evil.txt").exists()
