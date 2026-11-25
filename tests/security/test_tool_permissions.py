"""Security tests for tool permissions and agent privilege boundaries."""

import pytest

from app.models.tool import EvidenceKind, ToolInput, ToolOutput
from app.tools.base import ToolRegistry


class SpyTool:
    def __init__(self, name: str):
        self.name = name
        self.called = False

    async def execute(self, inp: ToolInput) -> ToolOutput:
        self.called = True
        return ToolOutput(success=True, result={"tool": self.name})


@pytest.mark.asyncio
async def test_agent_permission_boundaries():
    registry = ToolRegistry()
    tools = ["filesystem", "git", "shell", "docker", "http", "repo_inspect"]
    spy_tools = {name: SpyTool(name) for name in tools}
    for tool in spy_tools.values():
        registry.register(tool)

    # 1. Planner cannot use shell, docker, or http
    for forbidden in ["shell", "docker", "http"]:
        res = await registry.call(
            forbidden,
            ToolInput(arguments={}, requesting_agent="planner", mission_id="sec-p"),
        )
        assert res.success is False
        assert res.evidence.kind == EvidenceKind.PERMISSION_DENIED
        assert not spy_tools[forbidden].called

    # 2. Planner cannot write to filesystem
    res_pw = await registry.call(
        "filesystem",
        ToolInput(arguments={}, requesting_agent="planner", mission_id="sec-p"),
        operation="write",
    )
    assert res_pw.success is False
    assert res_pw.evidence.kind == EvidenceKind.PERMISSION_DENIED

    # 3. Coder cannot use shell, docker, http
    for forbidden in ["shell", "docker", "http"]:
        res = await registry.call(
            forbidden,
            ToolInput(arguments={}, requesting_agent="coder", mission_id="sec-c"),
        )
        assert res.success is False
        assert res.evidence.kind == EvidenceKind.PERMISSION_DENIED

    # 4. Verifier is read-only: cannot write to filesystem or commit git
    res_vw = await registry.call(
        "filesystem",
        ToolInput(arguments={}, requesting_agent="verifier", mission_id="sec-v"),
        operation="write",
    )
    assert res_vw.success is False
    assert res_vw.evidence.kind == EvidenceKind.PERMISSION_DENIED

    res_vc = await registry.call(
        "git",
        ToolInput(arguments={}, requesting_agent="verifier", mission_id="sec-v"),
        operation="commit",
    )
    assert res_vc.success is False
    assert res_vc.evidence.kind == EvidenceKind.PERMISSION_DENIED

    # 5. Non-controller cannot invoke rollback
    for agent in ["planner", "coder", "tester", "debugger", "verifier"]:
        res_rb = await registry.call(
            "git",
            ToolInput(arguments={}, requesting_agent=agent, mission_id="sec-rb"),
            operation="rollback",
        )
        assert res_rb.success is False
        assert res_rb.evidence.kind == EvidenceKind.PERMISSION_DENIED
        assert "rollback may only be invoked by the controller" in res_rb.error
