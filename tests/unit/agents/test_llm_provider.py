"""
Unit tests for the LLMProvider abstraction and StubLLMProvider (Phase 3).
"""

import pytest

from app.models.llm import (
    LLMProvider,
    LLMRequest,
    LLMResponse,
    Message,
    StubLLMProvider,
    TokenUsage,
    ToolSchema,
)


def test_stub_provider_protocol_conformance():
    stub = StubLLMProvider()
    assert isinstance(stub, LLMProvider)


@pytest.mark.asyncio
async def test_stub_provider_records_and_returns_response():
    expected_resp = LLMResponse(
        content="hello world",
        structured_output={"key": 123},
        usage=TokenUsage(prompt_tokens=5, completion_tokens=2, total_tokens=7),
    )
    provider = StubLLMProvider(expected_resp)

    req = LLMRequest(
        messages=[Message(role="user", content="ping")],
        tools=[ToolSchema(name="dummy", description="dummy tool")],
        temperature=0.0,
    )

    resp = await provider.complete(req)

    assert resp == expected_resp
    assert len(provider.calls) == 1
    assert provider.calls[0] == req
    assert provider.calls[0].messages[0].content == "ping"
