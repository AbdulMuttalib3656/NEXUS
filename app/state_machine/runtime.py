"""Deterministic, evidence-gated mission lifecycle (Phase 2)."""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from app.models.tool import Evidence, EvidenceKind


class MissionState(str, Enum):
    PLAN = "PLAN"; IMPLEMENT = "IMPLEMENT"; TEST = "TEST"; DEPLOY = "DEPLOY"
    OBSERVE = "OBSERVE"; DIAGNOSE = "DIAGNOSE"; REPAIR = "REPAIR"; VERIFY = "VERIFY"
    RELEASE = "RELEASE"; ROLLBACK = "ROLLBACK"; FAILED = "FAILED"; CANCELLED = "CANCELLED"


TERMINAL = frozenset({MissionState.RELEASE, MissionState.ROLLBACK, MissionState.FAILED, MissionState.CANCELLED})


class TransitionError(ValueError):
    """Raised for an invalid, unauthorized, or evidence-free transition."""


@dataclass(frozen=True)
class StateEvent:
    sequence: int
    from_state: MissionState | None
    to_state: MissionState
    reason: str
    evidence: dict[str, Any] | None
    timestamp: float = field(default_factory=time.time)


@dataclass(frozen=True)
class RejectedTransition:
    sequence: int
    from_state: MissionState | None
    attempted_to_state: MissionState
    actor: str
    reason: str
    evidence: dict[str, Any] | None
    timestamp: float = field(default_factory=time.time)


@dataclass
class Mission:
    id: str
    acceptance_criteria: list[str]
    state: MissionState = MissionState.PLAN
    recovery_attempts: int = 0
    events: list[StateEvent] = field(default_factory=list)
    rejected_transitions: list[RejectedTransition] = field(default_factory=list)
    config_overrides: dict[str, Any] = field(default_factory=dict)

    @property
    def terminal(self) -> bool:
        return self.state in TERMINAL


class InMemoryMissionStore:
    """Append-only Phase 2 persistence seam; events reconstruct mission state."""
    def __init__(self) -> None:
        self._missions: dict[str, Mission] = {}

    def create(
        self,
        mission_id: str,
        acceptance_criteria: list[str],
        config_overrides: dict[str, Any] | None = None,
    ) -> Mission:
        if mission_id in self._missions:
            raise ValueError("mission already exists")
        mission = Mission(
            mission_id,
            list(acceptance_criteria),
            config_overrides=config_overrides or {},
        )
        mission.events.append(StateEvent(1, None, MissionState.PLAN, "mission created", None))
        self._missions[mission_id] = mission
        return mission

    def get(self, mission_id: str) -> Mission:
        return self._missions[mission_id]

    def reconstruct(self, mission_id: str) -> Mission:
        source = self.get(mission_id)
        rebuilt = Mission(source.id, list(source.acceptance_criteria))
        rebuilt.events = list(source.events)
        rebuilt.rejected_transitions = list(source.rejected_transitions)
        rebuilt.state = rebuilt.events[-1].to_state
        rebuilt.recovery_attempts = sum(e.to_state is MissionState.DIAGNOSE for e in rebuilt.events)
        return rebuilt


class TransitionEvaluator:
    """The sole state mutator. Agents submit evidence; only controller transitions."""
    def __init__(self, store: InMemoryMissionStore, max_recovery_attempts: int = 3) -> None:
        self.store = store
        self.max_recovery_attempts = max_recovery_attempts

    def _record_rejection(
        self,
        mission: Mission,
        target: MissionState,
        actor: str,
        reason: str,
        evidence: Evidence | None,
    ) -> None:
        seq = len(mission.rejected_transitions) + 1
        rec = RejectedTransition(
            sequence=seq,
            from_state=mission.state,
            attempted_to_state=target,
            actor=actor,
            reason=reason,
            evidence=evidence.to_dict() if evidence else None,
        )
        mission.rejected_transitions.append(rec)

    def transition(self, mission_id: str, target: MissionState, evidence: Evidence | None = None, *, actor: str = "controller") -> Mission:
        mission = self.store.get(mission_id)
        if actor != "controller":
            self._record_rejection(mission, target, actor, "agents cannot transition mission state", evidence)
            raise TransitionError("agents cannot transition mission state")
        if mission.terminal:
            self._record_rejection(mission, target, actor, "terminal states cannot transition", evidence)
            raise TransitionError("terminal states cannot transition")
        if target is MissionState.CANCELLED:
            return self._record(mission, target, "user cancellation", evidence)
        if target is MissionState.DIAGNOSE and mission.recovery_attempts >= self.max_recovery_attempts:
            return self._record(mission, MissionState.ROLLBACK, "recovery budget exhausted", evidence)
        if not self._allowed(mission.state, target):
            msg = f"invalid transition: {mission.state.value} -> {target.value}"
            self._record_rejection(mission, target, actor, msg, evidence)
            raise TransitionError(msg)
        if not self._evidence_satisfies(mission, target, evidence):
            msg = f"required evidence missing for {mission.state.value} -> {target.value}"
            self._record_rejection(mission, target, actor, msg, evidence)
            raise TransitionError(msg)
        if target is MissionState.DIAGNOSE:
            mission.recovery_attempts += 1
        return self._record(mission, target, "evidence gate satisfied", evidence)

    def _record(self, mission: Mission, target: MissionState, reason: str, evidence: Evidence | None) -> Mission:
        mission.events.append(StateEvent(len(mission.events) + 1, mission.state, target, reason, evidence.to_dict() if evidence else None))
        mission.state = target
        return mission

    @staticmethod
    def _allowed(source: MissionState, target: MissionState) -> bool:
        graph = {
            MissionState.PLAN: {MissionState.IMPLEMENT, MissionState.FAILED},
            MissionState.IMPLEMENT: {MissionState.TEST, MissionState.DIAGNOSE, MissionState.FAILED},
            MissionState.TEST: {MissionState.DEPLOY, MissionState.DIAGNOSE, MissionState.ROLLBACK, MissionState.FAILED},
            MissionState.DEPLOY: {MissionState.OBSERVE, MissionState.DIAGNOSE, MissionState.ROLLBACK, MissionState.FAILED},
            MissionState.OBSERVE: {MissionState.VERIFY, MissionState.DIAGNOSE, MissionState.ROLLBACK, MissionState.FAILED},
            MissionState.DIAGNOSE: {MissionState.REPAIR, MissionState.ROLLBACK, MissionState.FAILED},
            MissionState.REPAIR: {MissionState.VERIFY, MissionState.DIAGNOSE, MissionState.ROLLBACK, MissionState.FAILED},
            MissionState.VERIFY: {MissionState.RELEASE, MissionState.DIAGNOSE, MissionState.ROLLBACK, MissionState.FAILED},
        }
        return target in graph.get(source, set())

    @staticmethod
    def _evidence_satisfies(mission: Mission, target: MissionState, evidence: Evidence | None) -> bool:
        if target in {MissionState.FAILED, MissionState.ROLLBACK}:
            return evidence is not None
        if evidence is None:
            return False
        p = evidence.payload
        checks = {
            MissionState.IMPLEMENT: evidence.kind is EvidenceKind.SUCCESS and bool(p.get("plan_steps")),
            MissionState.TEST: evidence.kind is EvidenceKind.GIT_COMMIT and bool(p.get("diff")),
            MissionState.DEPLOY: evidence.kind is EvidenceKind.TEST_PASS and p.get("failed_count") == 0,
            MissionState.OBSERVE: evidence.kind is EvidenceKind.DEPLOYMENT and p.get("status") == "started",
            MissionState.VERIFY: (evidence.kind is EvidenceKind.OBSERVATION and p.get("stable") is True) or (evidence.kind is EvidenceKind.TEST_PASS and p.get("originating_test_passed") is True),
            MissionState.DIAGNOSE: evidence.kind in {EvidenceKind.TEST_FAIL, EvidenceKind.FAILURE},
            MissionState.REPAIR: evidence.kind is EvidenceKind.SUCCESS and bool(p.get("root_cause_hypothesis")),
            MissionState.RELEASE: evidence.kind is EvidenceKind.TEST_PASS and p.get("passed") is True,
        }
        return checks.get(target, False)
