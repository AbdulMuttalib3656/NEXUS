"""
Comprehensive per-mission and campaign telemetry collector.

Source: Master Audit Specification §14 (TELEMETRY), docs/17-evaluation-metrics.md,
docs/22-observability-specification.md
"""

from __future__ import annotations

import time
from dataclasses import asdict, dataclass, field
from typing import Any

from app.models.tool import Evidence


@dataclass
class ToolCallTelemetry:
    tool_name: str
    arguments_sanitized: dict[str, Any]
    success: bool
    latency_ms: float
    permission_granted: bool
    evidence_kind: str | None = None
    error: str | None = None
    timestamp: float = field(default_factory=time.time)


@dataclass
class TransitionTelemetry:
    sequence: int
    from_state: str | None
    to_state: str
    reason: str
    evidence_kind: str | None
    evidence_payload: dict[str, Any] | None
    accepted: bool
    rejection_reason: str | None = None
    timestamp: float = field(default_factory=time.time)


@dataclass
class RecoveryTelemetry:
    fault_id: str | None
    diagnosis_hypothesis: str | None
    diagnosis_confidence: str | None
    repair_attempt: int
    originating_test_passed: bool
    verification_passed: bool
    recovery_succeeded: bool
    timestamp: float = field(default_factory=time.time)


@dataclass
class EvaluatorTelemetry:
    evaluator_run_id: str
    evaluator_container_id: str | None
    evaluator_repository_commit: str | None
    hidden_test_execution_status: str
    test_results: dict[str, Any]
    final_correctness_result: bool
    divergence_detected: bool
    duration_ms: int
    timestamp: float = field(default_factory=time.time)


@dataclass
class HumanInterventionTelemetry:
    occurred: bool = False
    intervention_type: str | None = None
    reason: str | None = None
    timestamp: float | None = None


@dataclass
class MissionTelemetry:
    """Complete per-mission audit telemetry record."""

    mission_id: str
    task_id: str
    condition: str
    repetition: int
    repository: str
    base_commit: str | None
    terminal_commit: str | None
    category: str
    complexity: int
    started_at: float
    completed_at: float | None = None
    duration_seconds: float = 0.0
    terminal_status: str = "IN_PROGRESS"

    # LLM Telemetry
    llm_call_count: int = 0
    llm_provider: str | None = None
    llm_model: str | None = None
    llm_total_latency_ms: float = 0.0
    llm_prompt_tokens: int = 0
    llm_completion_tokens: int = 0
    llm_total_tokens: int = 0
    llm_estimated_cost_usd: float = 0.0
    llm_calls: list[dict[str, Any]] = field(default_factory=list)

    # Tool Telemetry
    tool_call_count: int = 0
    tool_calls: list[dict[str, Any]] = field(default_factory=list)

    # Lifecycle Transitions (including rejected transitions)
    transitions: list[dict[str, Any]] = field(default_factory=list)
    rejected_transitions_count: int = 0

    # Recovery
    recovery_records: list[dict[str, Any]] = field(default_factory=list)

    # Evaluator
    evaluator: dict[str, Any] | None = None

    # Human intervention
    human_intervention: dict[str, Any] = field(
        default_factory=lambda: {"occurred": False, "intervention_type": None, "timestamp": None}
    )

    def finalize(self, terminal_status: str, terminal_commit: str | None = None) -> None:
        self.completed_at = time.time()
        self.duration_seconds = round(self.completed_at - self.started_at, 3)
        self.terminal_status = terminal_status
        if terminal_commit:
            self.terminal_commit = terminal_commit

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class MissionTelemetryCollector:
    """Manages recording and persistence of mission telemetry."""

    def __init__(
        self,
        mission_id: str,
        task_id: str,
        condition: str,
        repetition: int = 1,
        repository: str = "",
        base_commit: str | None = None,
        category: str = "",
        complexity: int = 1,
    ) -> None:
        self.telemetry = MissionTelemetry(
            mission_id=mission_id,
            task_id=task_id,
            condition=condition,
            repetition=repetition,
            repository=repository,
            base_commit=base_commit,
            terminal_commit=base_commit,
            category=category,
            complexity=complexity,
            started_at=time.time(),
        )

    def record_llm_call(self, call_data: dict[str, Any]) -> None:
        self.telemetry.llm_call_count += 1
        self.telemetry.llm_provider = call_data.get("provider", self.telemetry.llm_provider)
        self.telemetry.llm_model = call_data.get("model", self.telemetry.llm_model)
        self.telemetry.llm_total_latency_ms += call_data.get("latency_ms", 0.0)
        p_tok = call_data.get("prompt_tokens", 0)
        c_tok = call_data.get("completion_tokens", 0)
        self.telemetry.llm_prompt_tokens += p_tok
        self.telemetry.llm_completion_tokens += c_tok
        self.telemetry.llm_total_tokens += (p_tok + c_tok)

        # Estimate cost based on rough standard pricing (e.g. $0.59 / 1M prompt, $0.79 / 1M completion)
        cost = (p_tok * 0.00000059) + (c_tok * 0.00000079)
        self.telemetry.llm_estimated_cost_usd += cost

        # Store sanitized call record
        sanitized_call: dict[str, Any] = {}
        for k, v in call_data.items():
            if any(s in k.lower() for s in ("api_key", "secret", "password", "auth", "access_token", "refresh_token", "bearer", "private_key")):
                sanitized_call[k] = "[REDACTED]"
            elif isinstance(v, str):
                import re
                cleaned = re.sub(r"gsk_[A-Za-z0-9_]+", "[REDACTED_API_KEY]", v)
                cleaned = re.sub(r"Bearer\s+[A-Za-z0-9_\-\.]+", "Bearer [REDACTED]", cleaned, flags=re.IGNORECASE)
                sanitized_call[k] = cleaned
            else:
                sanitized_call[k] = v

        self.telemetry.llm_calls.append(sanitized_call)

    def record_tool_call(
        self,
        tool_name: str,
        arguments: dict[str, Any],
        success: bool,
        latency_ms: float,
        permission_granted: bool = True,
        evidence: Evidence | None = None,
        error: str | None = None,
    ) -> None:
        self.telemetry.tool_call_count += 1
        # Sanitize arguments: strip any key with 'key', 'secret', 'token', 'auth'
        sanitized_args = {}
        for k, v in arguments.items():
            if any(s in k.lower() for s in ["key", "secret", "token", "password", "auth"]):
                sanitized_args[k] = "[REDACTED]"
            else:
                sanitized_args[k] = v

        entry = ToolCallTelemetry(
            tool_name=tool_name,
            arguments_sanitized=sanitized_args,
            success=success,
            latency_ms=latency_ms,
            permission_granted=permission_granted,
            evidence_kind=evidence.kind.value if evidence else None,
            error=error,
        )
        self.telemetry.tool_calls.append(asdict(entry))

    def record_transition(
        self,
        from_state: str | None,
        to_state: str,
        reason: str,
        evidence: Evidence | None,
        accepted: bool = True,
        rejection_reason: str | None = None,
    ) -> None:
        seq = len(self.telemetry.transitions) + 1
        entry = TransitionTelemetry(
            sequence=seq,
            from_state=from_state,
            to_state=to_state,
            reason=reason,
            evidence_kind=evidence.kind.value if evidence else None,
            evidence_payload=evidence.payload if evidence else None,
            accepted=accepted,
            rejection_reason=rejection_reason,
        )
        self.telemetry.transitions.append(asdict(entry))
        if not accepted:
            self.telemetry.rejected_transitions_count += 1

    def record_recovery(
        self,
        fault_id: str | None,
        diagnosis_hypothesis: str | None,
        diagnosis_confidence: str | None,
        repair_attempt: int,
        originating_test_passed: bool,
        verification_passed: bool,
        recovery_succeeded: bool,
    ) -> None:
        rec = RecoveryTelemetry(
            fault_id=fault_id,
            diagnosis_hypothesis=diagnosis_hypothesis,
            diagnosis_confidence=diagnosis_confidence,
            repair_attempt=repair_attempt,
            originating_test_passed=originating_test_passed,
            verification_passed=verification_passed,
            recovery_succeeded=recovery_succeeded,
        )
        self.telemetry.recovery_records.append(asdict(rec))

    def record_evaluator(
        self,
        run_id: str | dict[str, Any] = "",
        container_id: str | None = None,
        repo_commit: str | None = None,
        status: str = "completed",
        test_results: dict[str, Any] | None = None,
        passed: bool = False,
        divergence: bool = False,
        duration_ms: int = 0,
    ) -> None:
        if isinstance(run_id, dict):
            d = run_id
            ev = EvaluatorTelemetry(
                evaluator_run_id=str(d.get("id") or d.get("evaluator_run_id") or ""),
                evaluator_container_id=d.get("container_id") or d.get("evaluator_container_id"),
                evaluator_repository_commit=d.get("evaluated_commit") or d.get("evaluator_repository_commit") or d.get("repo_commit"),
                hidden_test_execution_status=str(d.get("status") or ("passed" if d.get("passed") else "failed")),
                test_results=d.get("test_results") or {},
                final_correctness_result=bool(d.get("passed")),
                divergence_detected=bool(d.get("divergence_detected") or d.get("divergence")),
                duration_ms=int(d.get("duration_ms", 0)),
            )
            self.telemetry.evaluator = asdict(ev)
            return

        ev = EvaluatorTelemetry(
            evaluator_run_id=str(run_id),
            evaluator_container_id=container_id,
            evaluator_repository_commit=repo_commit,
            hidden_test_execution_status=status,
            test_results=test_results or {},
            final_correctness_result=passed,
            divergence_detected=divergence,
            duration_ms=duration_ms,
        )
        self.telemetry.evaluator = asdict(ev)

    def record_human_intervention(self, intervention_type: str, reason: str) -> None:
        self.telemetry.human_intervention = {
            "occurred": True,
            "intervention_type": intervention_type,
            "reason": reason,
            "timestamp": time.time(),
        }

    def finalize(self, terminal_status: str, terminal_commit: str | None = None) -> None:
        self.telemetry.finalize(terminal_status, terminal_commit)

    def to_dict(self) -> dict[str, Any]:
        return self.telemetry.to_dict()
