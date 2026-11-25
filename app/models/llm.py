"""
LLM provider abstraction (Phase 3).

All agent-LLM interaction goes through LLMProvider.  No agent or controller
code imports a provider SDK directly — this is what makes the architecture
provider-agnostic (NFR2, docs/05-ai-specification.md §1–3).

Secrets (GROQ_API_KEY) stay in environment variables / .env, never here.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable


@dataclass
class Message:
    """A single message in an LLM conversation."""

    role: str   # "system" | "user" | "assistant" | "tool"
    content: str


@dataclass
class ToolSchema:
    """Schema description of a tool available to the LLM via function-calling."""

    name: str
    description: str
    parameters: dict[str, Any] = field(default_factory=dict)


@dataclass
class ToolCallRequest:
    """A tool invocation the LLM has decided to make."""

    tool_name: str
    arguments: dict[str, Any] = field(default_factory=dict)
    call_id: str = ""


@dataclass
class TokenUsage:
    """Token usage reported by the provider."""

    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


@dataclass
class LLMRequest:
    """
    Provider-agnostic LLM request.

    Source: docs/05-ai-specification.md §2
    """

    messages: list[Message]
    tools: list[ToolSchema] | None = None
    response_schema: dict[str, Any] | None = None   # JSON schema for structured output
    max_tokens: int = 2048
    temperature: float = 0.2


@dataclass
class LLMResponse:
    """
    Provider-agnostic LLM response.

    Source: docs/05-ai-specification.md §2
    """

    content: str | None = None
    tool_calls: list[ToolCallRequest] | None = None
    structured_output: dict[str, Any] | None = None
    usage: TokenUsage = field(default_factory=TokenUsage)
    raw_provider_response: dict[str, Any] = field(default_factory=dict)


@runtime_checkable
class LLMProvider(Protocol):
    """
    Provider-agnostic LLM interface.

    Implementations: GroqProvider (real), StubLLMProvider (tests).
    Source: docs/05-ai-specification.md §1
    """

    async def complete(self, request: LLMRequest) -> LLMResponse:
        """Send a completion request; return a structured response."""
        ...


# ---------------------------------------------------------------------------
# Stub implementation for tests (no network, deterministic)
# ---------------------------------------------------------------------------

class StubLLMProvider:
    """
    Deterministic test stub that returns a fixed LLMResponse.

    Used in every Phase 3 unit test so tests never require a live Groq key.
    The stub ensures the provider abstraction is exercised without real I/O.
    """

    def __init__(self, response: LLMResponse | None = None) -> None:
        self._response = response or LLMResponse(
            content="stub response",
            structured_output={"stub": True},
            usage=TokenUsage(prompt_tokens=10, completion_tokens=5, total_tokens=15),
            raw_provider_response={"model": "stub"},
        )
        self.calls: list[LLMRequest] = []

    async def complete(self, request: LLMRequest) -> LLMResponse:
        """Record the request and return the preset response."""
        self.calls.append(request)
        return self._response
