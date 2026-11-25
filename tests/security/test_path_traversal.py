"""Security tests for path traversal prevention in filesystem tool."""

from pathlib import Path

import pytest

from app.models.tool import EvidenceKind, ToolInput
from app.tools.filesystem import FilesystemSecurityError, FilesystemTool, _resolve_and_check


@pytest.mark.asyncio
async def test_traversal_payloads_rejected(tmp_path: Path):
    workspace = tmp_path / "jail"
    workspace.mkdir()
    ws_str = str(workspace)

    tool = FilesystemTool()

    traversal_payloads = [
        "../secret.txt",
        "../../etc/passwd",
        "../../../Windows/System32/calc.exe",
        "dir/../../outside.txt",
        "./../../file",
        "sub/sub2/../../../../root.txt",
        "/etc/shadow",
        "C:\\Windows\\System32\\drivers\\etc\\hosts",
    ]

    for payload in traversal_payloads:
        # Test read
        read_inp = ToolInput(
            arguments={"operation": "read", "path": payload, "workspace_root": ws_str},
            requesting_agent="coder",
            mission_id="sec-mission",
        )
        res_read = await tool.execute(read_inp)
        assert res_read.success is False, f"Expected read payload '{payload}' to be rejected"
        assert res_read.evidence.kind == EvidenceKind.PERMISSION_DENIED

        # Test write
        write_inp = ToolInput(
            arguments={
                "operation": "write",
                "path": payload,
                "content": "hacked",
                "workspace_root": ws_str,
            },
            requesting_agent="coder",
            mission_id="sec-mission",
        )
        res_write = await tool.execute(write_inp)
        assert res_write.success is False, f"Expected write payload '{payload}' to be rejected"
        assert res_write.evidence.kind == EvidenceKind.PERMISSION_DENIED


def test_symlink_outside_jail_detected(tmp_path: Path):
    jail = tmp_path / "jail"
    jail.mkdir()
    outside_file = tmp_path / "outside_target.txt"
    outside_file.write_text("outside data")

    symlink_path = jail / "link_to_outside"
    try:
        symlink_path.symlink_to(outside_file)
    except (OSError, NotImplementedError):
        pytest.skip("Symlink creation requires elevated privileges or not supported on this OS")

    with pytest.raises(FilesystemSecurityError) as excinfo:
        _resolve_and_check(str(symlink_path), str(jail))
    assert "traversal rejected" in str(excinfo.value).lower()
