"""
Concrete Groq LLM Provider (Phase 3 / Pre-Live Implementation).

All model interaction goes through LLMProvider protocol.
Agents never call Groq SDK directly.
Source: docs/05-ai-specification.md §1–3, Master Audit §4.

Fix history (provider-layer only — benchmark protocol unchanged):
  - 429 handling: capture status+body into last_error; use rate-limit backoff; never produce "None" error.
  - JSON mode: guard ensures messages contain lowercase "json" before response_format is attached (Groq requirement).
  - Non-retryable 4xx (except 429): raised immediately; body text included in exception.
  - Inter-call delay: 1.5 s conservative pause before every attempt to reduce RPM bursts.
"""

from __future__ import annotations

import asyncio
import json
import re
import time
from dataclasses import dataclass
from typing import Any

import httpx

from app.config.settings import Settings, get_settings
from app.models.llm import (
    LLMProvider,
    LLMRequest,
    LLMResponse,
    TokenUsage,
)
from app.observability.logger import get_logger

_log = get_logger("app.llm.groq")

GROQ_DEFAULT_API_URL = "https://api.groq.com/openai/v1/chat/completions"

# Conservative inter-call pause (seconds) to prevent RPM burst on sequential missions.
# Does not affect the hard budget — budget counts successful check-and-consume calls.
_INTER_CALL_DELAY_SECONDS: float = 1.5

# Separate backoff for rate-limit (429) vs transient server (5xx) responses.
_RATE_LIMIT_BASE_BACKOFF: float = 5.0   # seconds; doubled per retry
_TRANSIENT_BASE_BACKOFF: float = 2.0    # seconds; doubled per retry
_MAX_BACKOFF: float = 30.0


def _is_retryable_status(status: int) -> bool:
    """Only 429 (rate limit) and 5xx (server errors) are retryable. 4xx client errors are not."""
    return status == 429 or status >= 500


def _build_error_str(status: int, body: str) -> str:
    """Format a compact, useful error description from an HTTP error response."""
    try:
        detail = json.loads(body)
        msg = detail.get("error", {}).get("message") or body[:300]
    except (json.JSONDecodeError, AttributeError):
        msg = body[:300]
    return f"HTTP {status}: {msg}"


def _ensure_json_keyword_in_messages(messages_payload: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    Groq's OpenAI-compatible JSON mode requires that the messages contain the
    lowercase word 'json' at least once (in any role's content).  If none of the
    current messages satisfy this, inject a brief system instruction so the API
    validator accepts the request.

    Returns the (potentially modified) messages list.  Does NOT mutate the
    original list; operates on a shallow copy of the outer list so the caller's
    copy of payload["messages"] is replaced.
    """
    combined_text = " ".join(m.get("content", "") for m in messages_payload).lower()
    if "json" in combined_text:
        return messages_payload  # Already satisfied — no change needed.

    # Prepend a minimal system instruction that satisfies the Groq validator.
    instruction = {
        "role": "system",
        "content": "You must respond with a valid json object as instructed below.",
    }
    return [instruction] + messages_payload


def _extract_json(text: str) -> dict[str, Any] | None:
    """Robustly parse JSON object from raw LLM text output."""
    if not text:
        return None
    s = text.strip()
    if s.startswith("```"):
        lines = s.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].startswith("```"):
            lines = lines[:-1]
        s = "\n".join(lines).strip()
    try:
        return json.loads(s)
    except (json.JSONDecodeError, ValueError):
        pass
    m = re.search(r"(\{.*\})", s, re.DOTALL)
    if m:
        try:
            return json.loads(m.group(1))
        except (json.JSONDecodeError, ValueError):
            pass
    return None


@dataclass
class LLMCallTelemetry:
    """Record of a single LLM invocation for experiment auditing."""

    provider: str
    model: str
    request_id: str | None
    timestamp: float
    latency_ms: float
    retries: int
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    status: str
    error: str | None
    temperature: float
    max_tokens: int
    http_status: int | None = None  # captured for 429/4xx/5xx diagnostics

    def to_dict(self) -> dict[str, Any]:
        return {
            "provider": self.provider,
            "model": self.model,
            "request_id": self.request_id,
            "timestamp": self.timestamp,
            "latency_ms": round(self.latency_ms, 2),
            "retries": self.retries,
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "total_tokens": self.total_tokens,
            "status": self.status,
            "error": self.error,
            "http_status": self.http_status,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
        }


class GroqProvider(LLMProvider):
    """
    Concrete implementation of LLMProvider for Groq inference.

    Features:
      - Strictly uses GROQ_API_KEY from settings / env (never logged or exposed)
      - Model configurable (reads Settings.llm_model or override)
      - Exponential backoff retry loop bounded by Settings.llm_retry_count
      - Telemetry recording for all calls (latency, tokens, retries, request_id, http_status)
      - Native JSON-object mode support for structured outputs
      - 429 / 5xx: retried with correct backoff; error always captured (never None)
      - Non-retryable 4xx: raised immediately with provider body included
      - Conservative inter-call delay to reduce sequential RPM burst
    """

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        base_url: str = GROQ_DEFAULT_API_URL,
        timeout_seconds: float = 60.0,
        max_retries: int = 3,
        settings: Settings | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._api_key = api_key or (
            self._settings.groq_api_key.get_secret_value()
            if hasattr(self._settings, "groq_api_key") and self._settings.groq_api_key
            else ""
        )
        self.model = model or getattr(self._settings, "llm_model", "")
        self.base_url = base_url
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries or getattr(self._settings, "llm_retry_count", 3)
        self.call_history: list[LLMCallTelemetry] = []

    def _get_headers(self) -> dict[str, str]:
        if not self._api_key:
            raise ValueError(
                "GROQ_API_KEY is not configured. Set GROQ_API_KEY in .env or environment."
            )
        return {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
            "User-Agent": "NEXUS-Autonomous-Orchestrator/1.0",
        }

    async def complete(self, request: LLMRequest) -> LLMResponse:
        """
        Send completion request to Groq with bounded retries and telemetry recording.

        Error handling:
          - 429 / 5xx: retried up to max_retries times with exponential backoff.
            last_error is ALWAYS set before any retry so the final exception is never
            "GroqProvider failed after N attempts: None".
          - Non-retryable 4xx (e.g. 400 Bad Request): raised immediately; body text
            included to surface provider validation messages (e.g. JSON mode errors).
          - Network/timeout exceptions: retried with same backoff; error captured.
        """
        if not self.model:
            raise ValueError(
                "No LLM model specified. Configure LLM_MODEL in .env or pass model to GroqProvider."
            )

        messages_payload = [{"role": m.role, "content": m.content} for m in request.messages]

        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages_payload,
            "temperature": request.temperature,
            "max_tokens": max(request.max_tokens, 4096),
        }

        # Explicitly set tool_choice to "none" when request.tools is absent/None
        if not getattr(request, "tools", None):
            payload["tool_choice"] = "none"

        # --- JSON mode: attach response_format only when messages satisfy Groq's requirement ---
        if request.response_schema is not None:
            # Ensure messages contain the lowercase word "json" (Groq API requirement).
            payload["messages"] = _ensure_json_keyword_in_messages(payload["messages"])

            payload["response_format"] = {"type": "json_object"}

            # Append a schema hint to the last user message (or add a new user message).
            schema_hint = (
                f"\n\nIMPORTANT: You must respond ONLY with a valid json object matching this schema:\n"
                f"{json.dumps(request.response_schema, indent=2)}"
            )
            if payload["messages"] and payload["messages"][-1]["role"] == "user":
                payload["messages"][-1]["content"] += schema_hint
            else:
                payload["messages"].append({"role": "user", "content": schema_hint})

        headers = self._get_headers()
        attempt = 0
        last_error: Exception | None = None
        last_http_status: int | None = None
        start_time = time.monotonic()
        call_timestamp = time.time()
        request_id: str | None = None

        while attempt <= self.max_retries:
            attempt += 1

            # Conservative inter-call pause; skip on first attempt to keep latency low.
            if attempt > 1:
                await asyncio.sleep(_INTER_CALL_DELAY_SECONDS)

            try:
                _log.info(
                    f"Dispatching LLM request to Groq (model={self.model}, attempt={attempt}/{self.max_retries + 1})"
                )
                async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                    resp = await client.post(self.base_url, headers=headers, json=payload)
                    request_id = resp.headers.get("x-request-id") or resp.headers.get("cf-ray")
                    last_http_status = resp.status_code

                    if resp.status_code == 429:
                        # Rate limit: capture the error, wait longer before retrying.
                        error_str = _build_error_str(resp.status_code, resp.text)
                        last_error = RuntimeError(error_str)
                        backoff = min(_RATE_LIMIT_BASE_BACKOFF * (2.0 ** (attempt - 1)), _MAX_BACKOFF)
                        _log.warning(
                            f"Groq rate limit (429) on attempt {attempt}: {error_str}. "
                            f"Backing off for {backoff:.1f}s before retry."
                        )
                        await asyncio.sleep(backoff)
                        continue

                    if resp.status_code >= 500:
                        # Transient server error: capture, backoff, retry.
                        error_str = _build_error_str(resp.status_code, resp.text)
                        last_error = RuntimeError(error_str)
                        backoff = min(_TRANSIENT_BASE_BACKOFF * (2.0 ** (attempt - 1)), _MAX_BACKOFF)
                        _log.warning(
                            f"Groq server error ({resp.status_code}) on attempt {attempt}: {error_str}. "
                            f"Backing off for {backoff:.1f}s."
                        )
                        await asyncio.sleep(backoff)
                        continue

                    if resp.status_code == 400:
                        body_lower = resp.text.lower()
                        # Groq JSON mode validation / generation error on server side
                        if (
                            "failed to generate json" in body_lower
                            or "failed to validate json" in body_lower
                        ) and "response_format" in payload:
                            _log.warning(
                                f"Groq JSON mode 400 on attempt {attempt}: {resp.text[:200]}. "
                                "Retrying without response_format and extracting JSON from output."
                            )
                            # Retry immediately without response_format
                            fallback_payload = dict(payload)
                            fallback_payload.pop("response_format", None)
                            fb_resp = await client.post(self.base_url, headers=headers, json=fallback_payload)
                            if fb_resp.status_code == 200:
                                resp = fb_resp
                                request_id = resp.headers.get("x-request-id") or resp.headers.get("cf-ray")
                                last_http_status = resp.status_code
                            else:
                                error_str = _build_error_str(fb_resp.status_code, fb_resp.text)
                                last_error = RuntimeError(error_str)
                                continue

                    if resp.status_code >= 400:
                        # Non-retryable client error (400, 401, 403, 404, …).
                        # Raise immediately — retrying will not fix a client-side error.
                        error_str = _build_error_str(resp.status_code, resp.text)
                        last_error = RuntimeError(error_str)
                        _log.error(
                            f"Groq non-retryable client error ({resp.status_code}): {error_str}"
                        )
                        elapsed_ms = (time.monotonic() - start_time) * 1000
                        telemetry = LLMCallTelemetry(
                            provider="groq",
                            model=self.model,
                            request_id=request_id,
                            timestamp=call_timestamp,
                            latency_ms=elapsed_ms,
                            retries=attempt - 1,
                            prompt_tokens=0,
                            completion_tokens=0,
                            total_tokens=0,
                            status="failed",
                            error=error_str,
                            http_status=resp.status_code,
                            temperature=request.temperature,
                            max_tokens=request.max_tokens,
                        )
                        self.call_history.append(telemetry)
                        raise last_error

                    # 2xx — success path
                    resp.raise_for_status()
                    data = resp.json()

                    elapsed_ms = (time.monotonic() - start_time) * 1000

                    # Parse response
                    choices = data.get("choices", [])
                    if not choices:
                        raise RuntimeError(f"Groq API returned empty choices: {data}")

                    first_choice = choices[0]
                    content = first_choice.get("message", {}).get("content", "")

                    # Extract usage
                    usage_data = data.get("usage", {})
                    usage = TokenUsage(
                        prompt_tokens=usage_data.get("prompt_tokens", 0),
                        completion_tokens=usage_data.get("completion_tokens", 0),
                        total_tokens=usage_data.get("total_tokens", 0),
                    )

                    # Extract structured output if schema requested
                    structured_out: dict[str, Any] | None = None
                    if request.response_schema is not None and content:
                        structured_out = _extract_json(content)
                        if not structured_out:
                            _log.warning("Failed to parse structured JSON from model content")

                    # Record telemetry
                    telemetry = LLMCallTelemetry(
                        provider="groq",
                        model=self.model,
                        request_id=request_id or data.get("id"),
                        timestamp=call_timestamp,
                        latency_ms=elapsed_ms,
                        retries=attempt - 1,
                        prompt_tokens=usage.prompt_tokens,
                        completion_tokens=usage.completion_tokens,
                        total_tokens=usage.total_tokens,
                        status="success",
                        error=None,
                        http_status=resp.status_code,
                        temperature=request.temperature,
                        max_tokens=request.max_tokens,
                    )
                    self.call_history.append(telemetry)

                    return LLMResponse(
                        content=content,
                        tool_calls=None,
                        structured_output=structured_out,
                        usage=usage,
                        raw_provider_response={
                            "id": data.get("id"),
                            "model": data.get("model", self.model),
                            "request_id": request_id,
                            "latency_ms": elapsed_ms,
                        },
                    )

            except (httpx.TimeoutException, httpx.NetworkError) as exc:
                last_error = exc
                backoff = min(_TRANSIENT_BASE_BACKOFF * (2.0 ** (attempt - 1)), _MAX_BACKOFF)
                _log.warning(
                    f"Groq network/timeout error on attempt {attempt}: {exc}. "
                    f"Retrying in {backoff:.1f}s..."
                )
                await asyncio.sleep(backoff)

            except RuntimeError:
                # Re-raise immediately for non-retryable errors (captured above).
                raise

        # All retries exhausted.
        elapsed_ms = (time.monotonic() - start_time) * 1000
        # last_error is guaranteed non-None here: every retry path that does `continue` sets it.
        err_msg = f"GroqProvider failed after {attempt} attempts: {last_error}"
        _log.error(err_msg)

        telemetry = LLMCallTelemetry(
            provider="groq",
            model=self.model,
            request_id=request_id,
            timestamp=call_timestamp,
            latency_ms=elapsed_ms,
            retries=attempt - 1,
            prompt_tokens=0,
            completion_tokens=0,
            total_tokens=0,
            status="failed",
            error=str(last_error),
            http_status=last_http_status,
            temperature=request.temperature,
            max_tokens=request.max_tokens,
        )
        self.call_history.append(telemetry)
        raise RuntimeError(err_msg) from last_error
