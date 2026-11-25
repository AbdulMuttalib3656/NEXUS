"""
Unit tests asserting secret isolation across the agent layer (Phase 3).

Guarantees:
- Agent context, requests, outputs, and evidence never expose API keys or .env secrets.
- docs/08-security-specification.md §Secret Management
"""

import pytest

from app.agents import PlannerAgent
from app.models.agent import AgentContext
from app.models.llm import LLMResponse, StubLLMProvider
from app.tools.base import ToolRegistry


@pytest.mark.asyncio
async def test_no_api_keys_leaked_in_agent_llm_request(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_super_secret_test_key_12345")

    provider = StubLLMProvider(
        LLMResponse(
            structured_output={
                "plan_steps": [{"id": "s1", "description": "desc", "maps_to_criteria": ["c1"]}],
            }
        )
    )
    tools = ToolRegistry()
    planner = PlannerAgent(provider, tools)

    ctx = AgentContext(
        mission_id="m-secret",
        state_name="PLAN",
        acceptance_criteria=["Criterion without secrets"],
        prior_evidence=[],
        mission_digest={"env": "safe"},
    )

    out = await planner.run(ctx)
    assert out.succeeded is True

    # Inspect the recorded LLM request sent to the provider
    assert len(provider.calls) == 1
    sent_request = provider.calls[0]

    secret = "gsk_super_secret_test_key_12345"
    for msg in sent_request.messages:
        assert secret not in msg.content

    # Inspect output and evidence
    assert secret not in out.summary
    assert secret not in str(out.structured_result)
    assert secret not in str(out.evidence)
