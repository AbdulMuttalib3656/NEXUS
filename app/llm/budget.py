"""
Hard live-call budget manager and enforcement middleware.

Source: Master Audit Specification §5 (HARD LIVE-CALL BUDGET)
Limits:
  - maximum 18 missions total
  - maximum 150 live LLM calls total
  - maximum 10 live LLM calls per mission
"""

from __future__ import annotations

import asyncio
import re
import time
from dataclasses import dataclass
from typing import Any

from app.models.llm import LLMProvider, LLMRequest, LLMResponse
from app.observability.logger import get_logger

_log = get_logger("app.llm.budget")


class BudgetExceededError(RuntimeError):
    """Raised when an LLM call would exceed mission or campaign budget."""


@dataclass
class MissionBudgetSnapshot:
    """Snapshot of budget state for a single mission."""

    mission_id: str
    campaign_calls_before: int
    mission_calls_consumed: int
    campaign_calls_after: int
    remaining_campaign_budget: int
    remaining_mission_budget: int
    exhausted: bool = False
    exhaustion_reason: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "mission_id": self.mission_id,
            "campaign_calls_before": self.campaign_calls_before,
            "mission_calls_consumed": self.mission_calls_consumed,
            "campaign_calls_after": self.campaign_calls_after,
            "remaining_campaign_budget": self.remaining_campaign_budget,
            "remaining_mission_budget": self.remaining_mission_budget,
            "exhausted": self.exhausted,
            "exhaustion_reason": self.exhaustion_reason,
        }


class CallBudgetManager:
    """
    Thread-safe, atomic call and mission budget manager.

    Enforces hard limits:
      - max_missions (default 18)
      - max_campaign_calls (default 150)
      - max_mission_calls (default 10)
    """

    def __init__(
        self,
        max_campaign_calls: int = 150,
        max_mission_calls: int = 10,
        max_missions: int = 18,
    ) -> None:
        self.max_campaign_calls = max_campaign_calls
        self.max_mission_calls = max_mission_calls
        self.max_missions = max_missions

        self._lock = asyncio.Lock()
        self._total_calls_consumed = 0
        self._missions_started = 0
        self._mission_calls: dict[str, int] = {}
        self._mission_initial_campaign_calls: dict[str, int] = {}
        self._mission_snapshots: dict[str, MissionBudgetSnapshot] = {}

    @property
    def total_calls_consumed(self) -> int:
        return self._total_calls_consumed

    @property
    def remaining_campaign_calls(self) -> int:
        return max(0, self.max_campaign_calls - self._total_calls_consumed)

    @property
    def missions_started(self) -> int:
        return self._missions_started

    def get_mission_calls(self, mission_id: str) -> int:
        return self._mission_calls.get(mission_id, 0)

    def get_remaining_mission_calls(self, mission_id: str) -> int:
        return max(0, self.max_mission_calls - self.get_mission_calls(mission_id))

    async def can_start_mission(self) -> tuple[bool, str | None]:
        """
        Check if a new mission is allowed to start.

        A mission cannot start if:
        1. Missions ceiling reached (max_missions)
        2. Remaining campaign calls < max_mission_calls (cannot complete under policy)
        """
        async with self._lock:
            if self._missions_started >= self.max_missions:
                return False, f"Campaign mission limit ({self.max_missions}) reached"
            if self.remaining_campaign_calls < self.max_mission_calls:
                return (
                    False,
                    (
                        f"Insufficient remaining campaign budget: {self.remaining_campaign_calls} "
                        f"available, but per-mission ceiling requires {self.max_mission_calls}"
                    ),
                )
            return True, None

    async def start_mission(self, mission_id: str) -> None:
        """Register start of a new mission under the budget."""
        async with self._lock:
            if self._missions_started >= self.max_missions:
                raise BudgetExceededError(
                    f"Cannot start mission '{mission_id}': total missions ({self._missions_started}) "
                    f"reached maximum allowed ({self.max_missions})."
                )
            if self.remaining_campaign_calls < self.max_mission_calls:
                raise BudgetExceededError(
                    f"Cannot start mission '{mission_id}': remaining campaign calls "
                    f"({self.remaining_campaign_calls}) are fewer than the required per-mission "
                    f"ceiling ({self.max_mission_calls})."
                )
            if mission_id not in self._mission_calls:
                self._missions_started += 1
                self._mission_calls[mission_id] = 0
                self._mission_initial_campaign_calls[mission_id] = self._total_calls_consumed

    async def check_and_consume_call(self, mission_id: str) -> None:
        """
        Atomically verify limits and consume exactly 1 call.

        Raises BudgetExceededError if limits would be violated.
        """
        async with self._lock:
            if mission_id not in self._mission_calls:
                # Auto-register if not explicitly started
                if self._missions_started >= self.max_missions:
                    raise BudgetExceededError(
                        f"Mission limit ({self.max_missions}) reached; cannot register '{mission_id}'"
                    )
                self._missions_started += 1
                self._mission_calls[mission_id] = 0
                self._mission_initial_campaign_calls[mission_id] = self._total_calls_consumed

            curr_mission_calls = self._mission_calls[mission_id]
            if curr_mission_calls >= self.max_mission_calls:
                reason = (
                    f"Mission '{mission_id}' reached per-mission call ceiling "
                    f"({self.max_mission_calls}). Further LLM calls rejected."
                )
                self._record_exhaustion(mission_id, reason)
                raise BudgetExceededError(reason)

            if self._total_calls_consumed >= self.max_campaign_calls:
                reason = (
                    f"Campaign limit reached: total calls ({self._total_calls_consumed}) "
                    f"exhausted maximum allowed ({self.max_campaign_calls})."
                )
                self._record_exhaustion(mission_id, reason)
                raise BudgetExceededError(reason)

            # Atomically increment
            self._mission_calls[mission_id] += 1
            self._total_calls_consumed += 1

            _log.info(
                f"Budget call consumed for mission {mission_id}: "
                f"mission={self._mission_calls[mission_id]}/{self.max_mission_calls}, "
                f"campaign={self._total_calls_consumed}/{self.max_campaign_calls}"
            )

    def _record_exhaustion(self, mission_id: str, reason: str) -> None:
        snapshot = self.get_mission_snapshot(mission_id)
        snapshot.exhausted = True
        snapshot.exhaustion_reason = reason
        self._mission_snapshots[mission_id] = snapshot

    def get_mission_snapshot(self, mission_id: str) -> MissionBudgetSnapshot:
        """Generate or retrieve the snapshot for a mission."""
        consumed = self._mission_calls.get(mission_id, 0)
        before = self._mission_initial_campaign_calls.get(mission_id, 0)
        rem_campaign = self.remaining_campaign_calls
        rem_mission = self.get_remaining_mission_calls(mission_id)
        existing = self._mission_snapshots.get(mission_id)
        exhausted = existing.exhausted if existing else (rem_mission == 0 or rem_campaign == 0)
        reason = existing.exhaustion_reason if existing else (
            "Per-mission call ceiling reached" if rem_mission == 0 else (
                "Campaign call budget exhausted" if rem_campaign == 0 else None
            )
        )
        return MissionBudgetSnapshot(
            mission_id=mission_id,
            campaign_calls_before=before,
            mission_calls_consumed=consumed,
            campaign_calls_after=self._total_calls_consumed,
            remaining_campaign_budget=rem_campaign,
            remaining_mission_budget=rem_mission,
            exhausted=exhausted,
            exhaustion_reason=reason,
        )

    def get_campaign_budget_report(self) -> dict[str, Any]:
        """Produce complete serializable campaign budget status."""
        return {
            "max_campaign_calls": self.max_campaign_calls,
            "max_mission_calls": self.max_mission_calls,
            "max_missions": self.max_missions,
            "total_calls_consumed": self._total_calls_consumed,
            "remaining_campaign_calls": self.remaining_campaign_calls,
            "missions_started": self._missions_started,
            "missions": {m_id: self.get_mission_snapshot(m_id).to_dict() for m_id in self._mission_calls},
        }


_SECRET_KEY_SUBSTRINGS: tuple[str, ...] = (
    "api_key",
    "secret",
    "password",
    "auth",
    "access_token",
    "refresh_token",
    "bearer",
    "private_key",
)


def _sanitize_call_data(data: dict[str, Any]) -> dict[str, Any]:
    """Redact credentials and API keys from LLM telemetry data."""
    sanitized: dict[str, Any] = {}
    for k, v in data.items():
        if any(s in k.lower() for s in _SECRET_KEY_SUBSTRINGS):
            sanitized[k] = "[REDACTED]"
        elif isinstance(v, str):
            cleaned = re.sub(r"gsk_[A-Za-z0-9_]+", "[REDACTED_API_KEY]", v)
            cleaned = re.sub(r"Bearer\s+[A-Za-z0-9_\-\.]+", "Bearer [REDACTED]", cleaned, flags=re.IGNORECASE)
            sanitized[k] = cleaned
        elif isinstance(v, dict):
            sanitized[k] = _sanitize_call_data(v)
        else:
            sanitized[k] = v
    return sanitized


class BudgetEnforcingLLMProvider:
    """
    LLMProvider wrapper that guarantees every single completion attempt
    is checked and accounted against the CallBudgetManager, and captures
    per-call telemetry into the active mission's MissionTelemetryCollector.
    """

    def __init__(
        self,
        inner_provider: LLMProvider,
        budget_manager: CallBudgetManager,
        active_mission_id: str | None = None,
        telemetry_collector: Any | None = None,
    ) -> None:
        self.inner_provider = inner_provider
        self.budget_manager = budget_manager
        self.active_mission_id = active_mission_id
        self._telemetry_collectors: dict[str, Any] = {}
        if active_mission_id and telemetry_collector:
            self._telemetry_collectors[active_mission_id] = telemetry_collector
        self._default_telemetry_collector = telemetry_collector

    def set_active_mission(
        self,
        mission_id: str,
        telemetry_collector: Any | None = None,
    ) -> None:
        self.active_mission_id = mission_id
        if telemetry_collector is not None:
            self._telemetry_collectors[mission_id] = telemetry_collector
            self._default_telemetry_collector = telemetry_collector

    def set_telemetry_collector(
        self,
        tc: Any | None,
        mission_id: str | None = None,
    ) -> None:
        if mission_id is not None:
            self._telemetry_collectors[mission_id] = tc
        elif self.active_mission_id:
            self._telemetry_collectors[self.active_mission_id] = tc
        self._default_telemetry_collector = tc

    def get_telemetry_collector(self, mission_id: str | None = None) -> Any | None:
        if mission_id and mission_id in self._telemetry_collectors:
            return self._telemetry_collectors[mission_id]
        return self._default_telemetry_collector

    async def complete(self, request: LLMRequest) -> LLMResponse:
        mission_id = self.active_mission_id or "default_mission"
        # Atomically check and consume budget BEFORE calling the provider
        await self.budget_manager.check_and_consume_call(mission_id)

        tc = self.get_telemetry_collector(mission_id)
        start_time = time.monotonic()
        call_error: Exception | None = None
        resp: LLMResponse | None = None
        initial_history_len = len(getattr(self.inner_provider, "call_history", []))

        try:
            resp = await self.inner_provider.complete(request)
            return resp
        except Exception as exc:
            call_error = exc
            raise
        finally:
            if tc is not None:
                call_data = self._build_call_telemetry_data(
                    request=request,
                    response=resp,
                    error=call_error,
                    elapsed_ms=(time.monotonic() - start_time) * 1000,
                    initial_history_len=initial_history_len,
                )
                tc.record_llm_call(call_data)

    def _build_call_telemetry_data(
        self,
        request: LLMRequest,
        response: LLMResponse | None,
        error: Exception | None,
        elapsed_ms: float,
        initial_history_len: int,
    ) -> dict[str, Any]:
        """Build sanitized telemetry dictionary for a single logical LLM invocation."""
        history = getattr(self.inner_provider, "call_history", None)
        if history and len(history) > initial_history_len:
            latest = history[-1]
            if hasattr(latest, "to_dict"):
                data = latest.to_dict()
            elif isinstance(latest, dict):
                data = dict(latest)
            else:
                data = vars(latest)
        else:
            provider_name = getattr(
                self.inner_provider,
                "provider_name",
                "groq" if "groq" in type(self.inner_provider).__name__.lower() else type(self.inner_provider).__name__,
            )
            raw = response.raw_provider_response if response else {}
            model_name = getattr(self.inner_provider, "model", raw.get("model", "unknown"))
            req_id = raw.get("request_id") or raw.get("id")
            if response is not None:
                p_tok = response.usage.prompt_tokens
                c_tok = response.usage.completion_tokens
                t_tok = response.usage.total_tokens
                lat = raw.get("latency_ms", round(elapsed_ms, 2))
                status = "success"
                err_str = None
                http_status = 200
            else:
                p_tok = 0
                c_tok = 0
                t_tok = 0
                lat = round(elapsed_ms, 2)
                status = "failed"
                err_str = str(error) if error else "Unknown error"
                http_status = getattr(error, "status_code", None)

            data = {
                "provider": provider_name,
                "model": model_name,
                "request_id": req_id,
                "latency_ms": lat,
                "retries": 0,
                "prompt_tokens": p_tok,
                "completion_tokens": c_tok,
                "total_tokens": t_tok,
                "status": status,
                "error": err_str,
                "http_status": http_status,
                "temperature": request.temperature,
                "max_tokens": request.max_tokens,
            }

        return _sanitize_call_data(data)
