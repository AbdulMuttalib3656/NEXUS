"""Unit tests for HTTPTool."""

import pytest

from app.models.tool import EvidenceKind, ToolInput
from app.tools.http import HTTPTool, _is_localhost


def test_is_localhost():
    assert _is_localhost("http://localhost:8000/api") is True
    assert _is_localhost("http://127.0.0.1:5000/health") is True
    assert _is_localhost("http://[::1]:8080/test") is True
    assert _is_localhost("https://example.com/api") is False
    assert _is_localhost("http://192.168.1.1/admin") is False
    assert _is_localhost("not-a-valid-url") is False


@pytest.mark.asyncio
async def test_http_rejects_external_by_default():
    tool = HTTPTool(allow_external=False)
    inp = ToolInput(
        arguments={"method": "GET", "url": "https://api.github.com"},
        requesting_agent="controller",
        mission_id="m-1",
    )
    res = await tool.execute(inp)
    assert res.success is False
    assert "not localhost" in res.error
    assert res.evidence.kind == EvidenceKind.PERMISSION_DENIED


@pytest.mark.asyncio
async def test_http_invalid_methods_and_args():
    tool = HTTPTool()

    # Missing url
    res_no_url = await tool.execute(
        ToolInput(arguments={"method": "GET"}, requesting_agent="controller", mission_id="m-1")
    )
    assert res_no_url.success is False
    assert "url is required" in res_no_url.error

    # Disallowed HTTP method
    res_bad_method = await tool.execute(
        ToolInput(
            arguments={"method": "TRACE", "url": "http://localhost:8000"},
            requesting_agent="controller",
            mission_id="m-1",
        )
    )
    assert res_bad_method.success is False
    assert "not allowed" in res_bad_method.error


@pytest.mark.asyncio
async def test_http_connection_failure_captured_as_evidence():
    # Attempting to connect to an unused localhost port should return failure evidence, not crash
    tool = HTTPTool()
    inp = ToolInput(
        arguments={"method": "GET", "url": "http://127.0.0.1:59999/test"},
        requesting_agent="controller",
        mission_id="m-1",
    )
    res = await tool.execute(inp)
    assert res.success is False
    assert "connection error" in res.error.lower()
    assert res.evidence.kind == EvidenceKind.FAILURE
