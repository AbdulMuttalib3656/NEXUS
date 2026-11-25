"""Unit tests for tool permissions and ToolRegistry."""

import pytest

from app.models.tool import EvidenceKind, ToolInput, ToolOutput
from app.tools.base import ToolRegistry, _check_permission


class DummyTool:
    def __init__(self, name: str):
        self.name = name

    async def execute(self, inp: ToolInput) -> ToolOutput:
        return ToolOutput(success=True, result={"executed": self.name})


def test_permission_matrix():
    # Planner
    assert _check_permission("planner", "filesystem")[0] is True
    assert _check_permission("planner", "git")[0] is True
    assert _check_permission("planner", "repo_inspect")[0] is True
    assert _check_permission("planner", "shell")[0] is False
    assert _check_permission("planner", "docker")[0] is False
    assert _check_permission("planner", "filesystem", operation="write")[0] is False

    # Coder
    assert _check_permission("coder", "filesystem")[0] is True
    assert _check_permission("coder", "filesystem", operation="write")[0] is True
    assert _check_permission("coder", "git")[0] is True
    assert _check_permission("coder", "shell")[0] is False
    assert _check_permission("coder", "docker")[0] is False

    # Verifier is read-only
    assert _check_permission("verifier", "filesystem")[0] is True
    assert _check_permission("verifier", "filesystem", operation="read")[0] is True
    assert _check_permission("verifier", "filesystem", operation="write")[0] is False
    assert _check_permission("verifier", "git", operation="commit")[0] is False
    assert _check_permission("verifier", "git", operation="rollback")[0] is False

    # Rollback restriction
    assert _check_permission("coder", "git", operation="rollback")[0] is False
    assert _check_permission("tester", "git", operation="rollback")[0] is False
    assert _check_permission("debugger", "git", operation="rollback")[0] is False
    assert _check_permission("controller", "git", operation="rollback")[0] is True

    # Unknown agent
    assert _check_permission("unknown_agent", "filesystem")[0] is False


@pytest.mark.asyncio
async def test_tool_registry_dispatch_and_enforcement():
    registry = ToolRegistry()
    registry.register(DummyTool("filesystem"))
    registry.register(DummyTool("shell"))

    # Allowed call
    coder_inp = ToolInput(
        arguments={"path": "test.txt"},
        requesting_agent="coder",
        mission_id="m-1",
    )
    res_coder = await registry.call("filesystem", coder_inp)
    assert res_coder.success is True
    assert res_coder.result["executed"] == "filesystem"

    # Blocked call: coder trying to use shell
    res_shell = await registry.call("shell", coder_inp)
    assert res_shell.success is False
    assert "Permission denied" in res_shell.error
    assert res_shell.evidence.kind == EvidenceKind.PERMISSION_DENIED

    # Unregistered tool called by controller
    controller_inp = ToolInput(
        arguments={},
        requesting_agent="controller",
        mission_id="m-1",
    )
    res_unregistered = await registry.call("nonexistent_tool", controller_inp)
    assert res_unregistered.success is False
    assert "not registered" in res_unregistered.error
