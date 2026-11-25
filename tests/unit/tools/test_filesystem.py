"""Unit tests for FilesystemTool."""

from pathlib import Path

import pytest

from app.models.tool import EvidenceKind, ToolInput
from app.tools.filesystem import FilesystemSecurityError, FilesystemTool, _resolve_and_check


@pytest.mark.asyncio
async def test_filesystem_write_read_list(tmp_path: Path):
    tool = FilesystemTool()
    workspace = str(tmp_path)

    # 1. Write file
    write_input = ToolInput(
        arguments={
            "operation": "write",
            "path": "sub/test.txt",
            "content": "Hello NEXUS",
            "workspace_root": workspace,
        },
        requesting_agent="coder",
        mission_id="m-1",
    )
    res_write = await tool.execute(write_input)
    assert res_write.success is True
    assert res_write.result["bytes_written"] == len("Hello NEXUS")
    assert res_write.evidence.kind == EvidenceKind.SUCCESS

    # 2. Read file
    read_input = ToolInput(
        arguments={
            "operation": "read",
            "path": "sub/test.txt",
            "workspace_root": workspace,
        },
        requesting_agent="coder",
        mission_id="m-1",
    )
    res_read = await tool.execute(read_input)
    assert res_read.success is True
    assert res_read.result["content"] == "Hello NEXUS"

    # 3. List directory
    list_input = ToolInput(
        arguments={
            "operation": "list",
            "path": "sub",
            "workspace_root": workspace,
        },
        requesting_agent="coder",
        mission_id="m-1",
    )
    res_list = await tool.execute(list_input)
    assert res_list.success is True
    assert len(res_list.result["entries"]) == 1
    assert res_list.result["entries"][0]["name"] == "test.txt"
    assert res_list.result["entries"][0]["type"] == "file"


@pytest.mark.asyncio
async def test_filesystem_path_traversal_blocked(tmp_path: Path):
    tool = FilesystemTool()
    workspace = str(tmp_path / "workspace")
    (tmp_path / "workspace").mkdir()
    outside_file = tmp_path / "secret.txt"
    outside_file.write_text("secret")

    # Relative traversal ../
    traversal_input = ToolInput(
        arguments={
            "operation": "read",
            "path": "../secret.txt",
            "workspace_root": workspace,
        },
        requesting_agent="coder",
        mission_id="m-1",
    )
    res = await tool.execute(traversal_input)
    assert res.success is False
    assert "Path traversal rejected" in res.error
    assert res.evidence.kind == EvidenceKind.PERMISSION_DENIED

    # Absolute path outside workspace
    abs_input = ToolInput(
        arguments={
            "operation": "read",
            "path": str(outside_file),
            "workspace_root": workspace,
        },
        requesting_agent="coder",
        mission_id="m-1",
    )
    res_abs = await tool.execute(abs_input)
    assert res_abs.success is False
    assert "Path traversal rejected" in res_abs.error


@pytest.mark.asyncio
async def test_filesystem_invalid_operations_and_missing_args(tmp_path: Path):
    tool = FilesystemTool()
    workspace = str(tmp_path)

    # Missing workspace_root
    no_ws = ToolInput(
        arguments={"operation": "read", "path": "test.txt"},
        requesting_agent="coder",
        mission_id="m-1",
    )
    res = await tool.execute(no_ws)
    assert res.success is False
    assert "workspace_root is required" in res.error

    # Unknown operation
    bad_op = ToolInput(
        arguments={"operation": "delete", "path": "test.txt", "workspace_root": workspace},
        requesting_agent="coder",
        mission_id="m-1",
    )
    res_op = await tool.execute(bad_op)
    assert res_op.success is False
    assert "Unknown filesystem operation" in res_op.error

    # Read non-existent file
    not_found = ToolInput(
        arguments={"operation": "read", "path": "nonexistent.txt", "workspace_root": workspace},
        requesting_agent="coder",
        mission_id="m-1",
    )
    res_nf = await tool.execute(not_found)
    assert res_nf.success is False
    assert "File not found" in res_nf.error


def test_resolve_and_check_direct(tmp_path: Path):
    ws = tmp_path / "ws"
    ws.mkdir()
    resolved = _resolve_and_check("nested/file.txt", str(ws))
    assert resolved == (ws / "nested/file.txt").resolve()

    with pytest.raises(FilesystemSecurityError):
        _resolve_and_check("../../outside.txt", str(ws))
