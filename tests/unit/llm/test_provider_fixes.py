"""
Tests for provider-layer fixes (Task 2, 3, 4, 5):

T1  — Normal completion returns content, correct usage, no error.
T2  — Structured JSON completion attaches response_format and parses JSON.
T3  — JSON mode always injects a valid json-keyword message before sending response_format.
T4  — Non-retryable 4xx (400) raises immediately with provider body in error text.
T5  — 429 responses retry with correct backoff and preserve useful error text (never "None").
T6  — Retry count is bounded by max_retries; exact number of HTTP calls is verifiable.
T7  — Budget accounting: BudgetEnforcingLLMProvider counts every check-and-consume call
      regardless of provider success/failure.
T8  — FailureCategory.PROVIDER exists and is separate from engineering categories.
T9  — _is_provider_error returns True for GroqProvider error messages.
T10 — _is_provider_error returns False for genuine code/test failures.
T11 — Lifecycle provider failure produces PROVIDER FailureRecord, not IMPLEMENTATION/RECOVERY.
T12 — Lifecycle provider failure terminates in FAILED, not DIAGNOSE (no recovery loop).
T13 — _ensure_json_keyword_in_messages: message already containing "json" is not modified.
T14 — _ensure_json_keyword_in_messages: message lacking "json" has instruction prepended.
T15 — LLMCallTelemetry.http_status is populated on both success and failure paths.
T16 — tool_choice is 'none' when tools is absent / None.
T17 — tool_choice is not forced to 'none' when tools are provided.
T18 — BudgetEnforcingLLMProvider updates telemetry exactly once on success.
T19 — Underlying HTTP retries do not produce multiple logical telemetry calls.
T20 — BudgetEnforcingLLMProvider records telemetry on failed LLM call.
T21 — Secret redaction in telemetry call records.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.llm.groq import GroqProvider, _ensure_json_keyword_in_messages
from app.models.failure import FailureCategory
from app.models.llm import LLMRequest, Message

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_groq(api_key: str = "test-key", model: str = "test-model", max_retries: int = 1) -> GroqProvider:
    settings = MagicMock()
    settings.groq_api_key.get_secret_value.return_value = api_key
    settings.llm_model = model
    settings.llm_retry_count = max_retries
    return GroqProvider(api_key=api_key, model=model, max_retries=max_retries, settings=settings)


def _success_response(content: str = "hello") -> MagicMock:
    resp = MagicMock()
    resp.status_code = 200
    resp.headers = {}
    resp.json.return_value = {
        "id": "chatcmpl-test",
        "model": "test-model",
        "choices": [{"message": {"role": "assistant", "content": content}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
    }
    resp.raise_for_status = MagicMock()
    return resp


def _error_response(status: int, body: str) -> MagicMock:
    resp = MagicMock()
    resp.status_code = status
    resp.headers = {}
    resp.text = body
    resp.raise_for_status = MagicMock(side_effect=Exception(f"HTTP {status}"))
    return resp


def _simple_request(schema: dict | None = None) -> LLMRequest:
    return LLMRequest(
        messages=[Message(role="user", content="Say hello")],
        max_tokens=32,
        temperature=0.0,
        response_schema=schema,
    )


def _patch_client(return_value):
    """Context-manager helper that patches httpx.AsyncClient."""
    MockClient = MagicMock()
    mock_client = MagicMock()
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)
    if callable(return_value) and not isinstance(return_value, MagicMock):
        mock_client.post = AsyncMock(side_effect=return_value)
    else:
        mock_client.post = AsyncMock(return_value=return_value)
    MockClient.return_value = mock_client
    return patch("httpx.AsyncClient", MockClient)


# ---------------------------------------------------------------------------
# T1 — Normal completion
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_t1_normal_completion():
    groq = _make_groq()
    with _patch_client(_success_response("hello world")):
        resp = await groq.complete(_simple_request())

    assert resp.content == "hello world"
    assert resp.usage.total_tokens == 15
    assert len(groq.call_history) == 1
    assert groq.call_history[0].status == "success"
    assert groq.call_history[0].error is None


# ---------------------------------------------------------------------------
# T2 — Structured JSON completion
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_t2_structured_json_completion():
    groq = _make_groq()
    json_body = '{"completed": true, "summary": "done"}'
    with _patch_client(_success_response(json_body)):
        schema = {"type": "object", "properties": {"completed": {"type": "boolean"}}}
        resp = await groq.complete(_simple_request(schema=schema))

    assert resp.structured_output == {"completed": True, "summary": "done"}


# ---------------------------------------------------------------------------
# T3 — JSON mode message contains "json" keyword
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_t3_json_mode_messages_contain_json_keyword():
    groq = _make_groq()
    captured_payload: dict | None = None

    async def fake_post(url, headers, json):
        nonlocal captured_payload
        captured_payload = json
        return _success_response('{"x": 1}')

    with patch("asyncio.sleep", new_callable=AsyncMock), _patch_client(fake_post):
        schema = {"type": "object"}
        req = LLMRequest(
            messages=[Message(role="user", content="Do something")],
            response_schema=schema,
            max_tokens=64,
        )
        await groq.complete(req)

    assert captured_payload is not None
    assert captured_payload.get("response_format") == {"type": "json_object"}
    all_content = " ".join(m["content"] for m in captured_payload["messages"]).lower()
    assert "json" in all_content, "Groq JSON mode requires 'json' in messages"


# ---------------------------------------------------------------------------
# T4 — 400 raises immediately with useful body text
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_t4_400_raises_immediately_with_body():
    groq = _make_groq(max_retries=3)
    body = '{"error":{"message":"messages must contain json","type":"invalid_request_error"}}'
    call_count = 0

    async def fake_post(url, headers, json):
        nonlocal call_count
        call_count += 1
        return _error_response(400, body)

    with (
        patch("asyncio.sleep", new_callable=AsyncMock),
        _patch_client(fake_post),
        pytest.raises(RuntimeError) as exc_info,
    ):
        await groq.complete(_simple_request())

    assert call_count == 1, f"Expected 1 attempt for 400, got {call_count}"
    assert "400" in str(exc_info.value)
    assert "json" in str(exc_info.value).lower()


# ---------------------------------------------------------------------------
# T5 — 429 preserves useful error text (never "None")
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_t5_429_preserves_useful_error():
    groq = _make_groq(max_retries=1)
    body = '{"error":{"message":"Rate limit exceeded","type":"rate_limit_error"}}'

    with (
        patch("asyncio.sleep", new_callable=AsyncMock),
        _patch_client(_error_response(429, body)),
        pytest.raises(RuntimeError) as exc_info,
    ):
        await groq.complete(_simple_request())

    error_text = str(exc_info.value)
    assert "None" not in error_text, "Error must never be 'None'"
    assert "429" in error_text, "Error must include HTTP status"
    assert groq.call_history[-1].http_status == 429
    assert groq.call_history[-1].error is not None
    assert "None" not in (groq.call_history[-1].error or "")


# ---------------------------------------------------------------------------
# T6 — Retry count is bounded
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_t6_retry_count_bounded():
    groq = _make_groq(max_retries=2)
    call_count = 0

    async def fake_post(url, headers, json):
        nonlocal call_count
        call_count += 1
        return _error_response(429, '{"error":{"message":"rate limit"}}')

    with (
        patch("asyncio.sleep", new_callable=AsyncMock),
        _patch_client(fake_post),
        pytest.raises(RuntimeError),
    ):
        await groq.complete(_simple_request())

    assert call_count == 3, f"Expected 3 attempts (1+2 retries), got {call_count}"


# ---------------------------------------------------------------------------
# T7 — Budget accounting
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_t7_budget_accounting_correct():
    """BudgetEnforcingLLMProvider consumes budget even when provider raises."""
    from app.llm.budget import BudgetEnforcingLLMProvider, CallBudgetManager

    settings = MagicMock()
    settings.groq_api_key.get_secret_value.return_value = "key"
    settings.llm_model = "model"
    settings.llm_retry_count = 0
    groq = GroqProvider(api_key="key", model="model", max_retries=0, settings=settings)

    budget = CallBudgetManager(max_campaign_calls=10, max_mission_calls=5, max_missions=1)
    provider = BudgetEnforcingLLMProvider(groq, budget)
    await budget.start_mission("m1")
    provider.set_active_mission("m1")

    with (
        patch("asyncio.sleep", new_callable=AsyncMock),
        _patch_client(_error_response(400, '{"error":{"message":"bad"}}')),
        pytest.raises(RuntimeError),
    ):
        await provider.complete(_simple_request())

    assert budget.get_mission_calls("m1") == 1
    assert budget.total_calls_consumed == 1


# ---------------------------------------------------------------------------
# T8 — FailureCategory.PROVIDER exists
# ---------------------------------------------------------------------------


def test_t8_provider_failure_category_exists():
    assert FailureCategory.PROVIDER == "provider"
    assert FailureCategory.PROVIDER is not FailureCategory.IMPLEMENTATION
    assert FailureCategory.PROVIDER is not FailureCategory.RECOVERY
    assert FailureCategory.PROVIDER is not FailureCategory.TEST


# ---------------------------------------------------------------------------
# T9 — _is_provider_error True
# ---------------------------------------------------------------------------


def test_t9_is_provider_error_true():
    from app.controller.lifecycle import _is_provider_error
    from app.models.agent import AgentOutput, AgentRole

    def _out(errors, summary=""):
        return AgentOutput(agent=AgentRole.CODER, mission_id="m", errors=errors, summary=summary)

    assert _is_provider_error(_out(["Unexpected: GroqProvider failed after 4 attempts: HTTP 429: Rate limit exceeded"]))
    assert _is_provider_error(_out(["Unexpected: GroqProvider failed after 4 attempts: HTTP 400: messages must contain json"]))
    assert _is_provider_error(_out([], summary="Unexpected agent error: GroqProvider failed after 4 attempts: HTTP 429"))
    assert _is_provider_error(_out(["GROQ_API_KEY is not configured"]))
    assert _is_provider_error(_out(["No LLM model specified"]))


# ---------------------------------------------------------------------------
# T10 — _is_provider_error False for engineering failures
# ---------------------------------------------------------------------------


def test_t10_is_provider_error_false_for_engineering():
    from app.controller.lifecycle import _is_provider_error
    from app.models.agent import AgentOutput, AgentRole

    def _out(errors, summary=""):
        return AgentOutput(agent=AgentRole.CODER, mission_id="m", errors=errors, summary=summary)

    assert not _is_provider_error(_out(["Missing diff or commit_message in Coder output"]))
    assert not _is_provider_error(_out(["Test failed: AssertionError in test_feature.py"]))
    assert not _is_provider_error(_out(["Contract violation: agent run in wrong state"]))
    assert not _is_provider_error(_out([], summary="Coder failed to produce valid code changes"))


# ---------------------------------------------------------------------------
# T11/T12 — Lifecycle provider failure → PROVIDER category, FAILED terminal
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_t11_t12_lifecycle_provider_failure_classification():
    from app.controller.lifecycle import LifecycleRunner
    from app.models.agent import AgentOutput, AgentRole
    from app.state_machine.runtime import InMemoryMissionStore, MissionState, TransitionEvaluator
    from app.tools.base import ToolRegistry

    store = InMemoryMissionStore()
    evaluator = TransitionEvaluator(store, max_recovery_attempts=3)
    store.create("m1", ["criterion A"])

    tools = ToolRegistry()
    llm = MagicMock()
    runner = LifecycleRunner(evaluator=evaluator, tools=tools, llm=llm)

    provider_output = AgentOutput(
        agent=AgentRole.PLANNER,
        mission_id="m1",
        summary="Unexpected agent error: GroqProvider failed after 4 attempts: HTTP 429: Rate limit exceeded",
        errors=["Unexpected: GroqProvider failed after 4 attempts: HTTP 429: Rate limit exceeded"],
    )
    runner.agents[AgentRole.PLANNER] = MagicMock()
    runner.agents[AgentRole.PLANNER].run = AsyncMock(return_value=provider_output)

    mission, _ = await runner.run_step("m1")

    assert len(runner.failures) == 1
    assert runner.failures[0].category is FailureCategory.PROVIDER
    assert mission.state is MissionState.FAILED
    assert runner.failures[0].raw_output.get("failure_kind") == "provider_infrastructure"


# ---------------------------------------------------------------------------
# T13 — _ensure_json_keyword: already present → no change
# ---------------------------------------------------------------------------


def test_t13_json_keyword_already_present_no_change():
    msgs = [{"role": "user", "content": "Respond with a json object"}]
    result = _ensure_json_keyword_in_messages(msgs)
    assert result is msgs


# ---------------------------------------------------------------------------
# T14 — _ensure_json_keyword: missing → instruction prepended
# ---------------------------------------------------------------------------


def test_t14_json_keyword_missing_instruction_prepended():
    msgs = [{"role": "user", "content": "Do something"}]
    result = _ensure_json_keyword_in_messages(msgs)
    assert len(result) == 2
    assert result[0]["role"] == "system"
    assert "json" in result[0]["content"].lower()
    assert result[1] == msgs[0]


# ---------------------------------------------------------------------------
# T15 — http_status populated in telemetry
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_t15_telemetry_http_status_populated():
    groq = _make_groq()
    with _patch_client(_success_response("ok")):
        await groq.complete(_simple_request())

    assert groq.call_history[0].http_status == 200


# ---------------------------------------------------------------------------
# T16 — tool_choice is 'none' when tools is absent / None
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_t16_tool_choice_none_when_tools_absent():
    groq = _make_groq()
    captured_payload: dict | None = None

    async def fake_post(url, headers, json):
        nonlocal captured_payload
        captured_payload = json
        return _success_response("ok")

    with _patch_client(fake_post):
        req = LLMRequest(messages=[Message(role="user", content="Hello")], tools=None)
        await groq.complete(req)

    assert captured_payload is not None
    assert captured_payload.get("tool_choice") == "none"


# ---------------------------------------------------------------------------
# T17 — tool_choice is not forced to 'none' when tools are provided
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_t17_tool_choice_omitted_when_tools_present():
    from app.models.llm import ToolSchema

    groq = _make_groq()
    captured_payload: dict | None = None

    async def fake_post(url, headers, json):
        nonlocal captured_payload
        captured_payload = json
        return _success_response("ok")

    with _patch_client(fake_post):
        req = LLMRequest(
            messages=[Message(role="user", content="Hello")],
            tools=[ToolSchema(name="my_tool", description="test tool")],
        )
        await groq.complete(req)

    assert captured_payload is not None
    assert captured_payload.get("tool_choice") != "none"


# ---------------------------------------------------------------------------
# T18 — BudgetEnforcingLLMProvider updates telemetry exactly once on success
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_t18_budget_llm_updates_telemetry_exactly_once_on_success():
    from app.llm.budget import BudgetEnforcingLLMProvider, CallBudgetManager
    from app.telemetry.collector import MissionTelemetryCollector

    groq = _make_groq()
    budget = CallBudgetManager(max_campaign_calls=10, max_mission_calls=5)
    tc = MissionTelemetryCollector(mission_id="m1", task_id="t1", condition="condition_c")

    provider = BudgetEnforcingLLMProvider(groq, budget, active_mission_id="m1", telemetry_collector=tc)

    with _patch_client(_success_response("response content")):
        resp = await provider.complete(_simple_request())

    assert resp.content == "response content"
    assert budget.get_mission_calls("m1") == 1
    assert tc.telemetry.llm_call_count == 1
    assert tc.telemetry.llm_prompt_tokens == 10
    assert tc.telemetry.llm_completion_tokens == 5
    assert tc.telemetry.llm_total_tokens == 15
    assert len(tc.telemetry.llm_calls) == 1
    call = tc.telemetry.llm_calls[0]
    assert call["status"] == "success"
    assert call["http_status"] == 200
    assert call["retries"] == 0


# ---------------------------------------------------------------------------
# T19 — Underlying HTTP retries do not produce multiple logical telemetry calls
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_t19_underlying_retries_do_not_produce_multiple_mission_telemetry_calls():
    from app.llm.budget import BudgetEnforcingLLMProvider, CallBudgetManager
    from app.telemetry.collector import MissionTelemetryCollector

    groq = _make_groq(max_retries=3)
    budget = CallBudgetManager(max_campaign_calls=10, max_mission_calls=5)
    tc = MissionTelemetryCollector(mission_id="m1", task_id="t1", condition="condition_b")

    provider = BudgetEnforcingLLMProvider(groq, budget, active_mission_id="m1", telemetry_collector=tc)

    call_count = 0

    async def fake_post(url, headers, json):
        nonlocal call_count
        call_count += 1
        if call_count < 3:
            return _error_response(429, "rate limit exceeded")
        return _success_response("recovered")

    with patch("asyncio.sleep", new_callable=AsyncMock), _patch_client(fake_post):
        resp = await provider.complete(_simple_request())

    assert resp.content == "recovered"
    # HTTP client was called 3 times (2 retries + 1 success)
    assert call_count == 3
    # But logical budget consumption is exactly 1
    assert budget.get_mission_calls("m1") == 1
    # And mission telemetry LLM call count is EXACTLY 1
    assert tc.telemetry.llm_call_count == 1
    assert len(tc.telemetry.llm_calls) == 1
    assert tc.telemetry.llm_calls[0]["retries"] == 2
    assert tc.telemetry.llm_calls[0]["status"] == "success"
    assert tc.telemetry.llm_calls[0]["http_status"] == 200


# ---------------------------------------------------------------------------
# T20 — BudgetEnforcingLLMProvider records telemetry on failed LLM call
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_t20_budget_llm_records_telemetry_on_failure():
    from app.llm.budget import BudgetEnforcingLLMProvider, CallBudgetManager
    from app.telemetry.collector import MissionTelemetryCollector

    groq = _make_groq(max_retries=1)
    budget = CallBudgetManager(max_campaign_calls=10, max_mission_calls=5)
    tc = MissionTelemetryCollector(mission_id="m1", task_id="t1", condition="condition_a")

    provider = BudgetEnforcingLLMProvider(groq, budget, active_mission_id="m1", telemetry_collector=tc)

    async def fake_post(url, headers, json):
        return _error_response(400, "Bad Request: Tool choice is none, but model called a tool")

    with (
        patch("asyncio.sleep", new_callable=AsyncMock),
        _patch_client(fake_post),
        pytest.raises(RuntimeError),
    ):
        await provider.complete(_simple_request())

    # Call was consumed from budget
    assert budget.get_mission_calls("m1") == 1
    # Telemetry recorded the failed call
    assert tc.telemetry.llm_call_count == 1
    assert len(tc.telemetry.llm_calls) == 1
    call = tc.telemetry.llm_calls[0]
    assert call["status"] == "failed"
    assert call["http_status"] == 400
    assert "Tool choice is none" in call["error"]


# ---------------------------------------------------------------------------
# T21 — Secret redaction in telemetry call records
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_t21_telemetry_secret_redaction():
    from app.llm.budget import BudgetEnforcingLLMProvider, CallBudgetManager
    from app.telemetry.collector import MissionTelemetryCollector

    groq = _make_groq()
    budget = CallBudgetManager(max_campaign_calls=10, max_mission_calls=5)
    tc = MissionTelemetryCollector(mission_id="m1", task_id="t1", condition="condition_c")

    provider = BudgetEnforcingLLMProvider(groq, budget, active_mission_id="m1", telemetry_collector=tc)

    fake_error_msg = "Error with key gsk_abcdef1234567890 and Bearer secret_token_xyz"

    async def fake_post(url, headers, json):
        return _error_response(400, fake_error_msg)

    with (
        patch("asyncio.sleep", new_callable=AsyncMock),
        _patch_client(fake_post),
        pytest.raises(RuntimeError),
    ):
        await provider.complete(_simple_request())

    assert len(tc.telemetry.llm_calls) == 1
    call = tc.telemetry.llm_calls[0]
    err = call.get("error", "")
    assert "gsk_abcdef1234567890" not in err
    assert "[REDACTED_API_KEY]" in err or "[REDACTED" in err
    assert "secret_token_xyz" not in err
