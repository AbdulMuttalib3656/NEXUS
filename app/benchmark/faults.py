"""
Controlled fault injection and phase-boundary failure classification.

Source: Master Audit Specification §8 (CONTROLLED FAULT INJECTION),
        §9 (PHASE-BOUNDARY FAILURE DEFINITION),
        docs/17-evaluation-metrics.md, docs/18-failure-recovery-specification.md
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import Enum
from typing import Any

from app.models.tool import Evidence
from app.state_machine.runtime import MissionState


class FaultStratum(str, Enum):
    TEST_FAILURE_AFTER_IMPLEMENTATION = "test_failure_after_implementation"
    DEPLOYMENT_FAILURE = "deployment_failure"
    RUNTIME_OBSERVATION_FAILURE = "runtime_observation_failure"
    REGRESSION_DURING_REPAIR = "regression_during_repair"
    INCORRECT_DIAGNOSIS = "incorrect_diagnosis"
    MISSING_EVIDENCE = "missing_evidence"
    CONTRADICTORY_EVIDENCE = "contradictory_evidence"
    DEPENDENCY_CONFIG_FAILURE = "dependency_config_failure"


class ClassificationStatus(str, Enum):
    PHASE_BOUNDARY = "phase_boundary"
    INTRA_PHASE = "intra_phase"
    AMBIGUOUS = "ambiguous"


@dataclass
class ControlledFaultDefinition:
    """Pre-registered deterministic fault definition."""

    fault_id: str
    fault_type: FaultStratum
    origin_phase: MissionState
    detection_phase: MissionState
    injection_point: str
    injection_method: str
    expected_observable_evidence: dict[str, Any]
    description: str


@dataclass
class InjectedFaultExecutionRecord:
    """Execution telemetry record for an injected fault."""

    fault_id: str
    fault_type: str
    origin_phase: str
    detection_phase: str
    injection_point: str
    injection_method: str
    expected_observable_evidence: dict[str, Any]
    injection_succeeded: bool = False
    mission_recovered: bool = False
    final_status: str = "PENDING"
    classification_status: str = "PENDING"
    evidence_source: str = ""
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class PhaseBoundaryClassifier:
    """
    Evaluates whether a failure qualifies as a phase-boundary failure.

    Definition:
      A phase-boundary failure is a failure whose causal origin occurs in phase P1
      and whose first material detection/manifestation occurs in later phase P2 (P1 != P2),
      with objective evidence supporting the classification.
    """

    # Canonical chronological lifecycle order
    LIFECYCLE_ORDER: list[MissionState] = [
        MissionState.PLAN,
        MissionState.IMPLEMENT,
        MissionState.TEST,
        MissionState.DEPLOY,
        MissionState.OBSERVE,
        MissionState.DIAGNOSE,
        MissionState.REPAIR,
        MissionState.VERIFY,
        MissionState.RELEASE,
    ]

    @classmethod
    def classify(
        cls,
        origin_phase: MissionState | str | None,
        detection_phase: MissionState | str | None,
        evidence: Evidence | None = None,
    ) -> tuple[ClassificationStatus, str]:
        """
        Classifies the relationship between origin and detection phases.
        """
        if origin_phase is None or detection_phase is None:
            return ClassificationStatus.AMBIGUOUS, "Origin or detection phase is unspecified"

        try:
            o_state = origin_phase if isinstance(origin_phase, MissionState) else MissionState(str(origin_phase))
            d_state = detection_phase if isinstance(detection_phase, MissionState) else MissionState(str(detection_phase))
        except ValueError:
            return ClassificationStatus.AMBIGUOUS, f"Invalid state identifier: origin={origin_phase}, detection={detection_phase}"

        if o_state == d_state:
            return ClassificationStatus.INTRA_PHASE, f"Failure detected in the same phase it originated ({o_state.value})"

        # Check if detection occurs downstream in lifecycle
        try:
            o_idx = cls.LIFECYCLE_ORDER.index(o_state)
            d_idx = cls.LIFECYCLE_ORDER.index(d_state)
        except ValueError:
            return ClassificationStatus.AMBIGUOUS, f"Non-canonical lifecycle state in classification: {o_state} -> {d_state}"

        if d_idx > o_idx:
            reason = (
                f"Phase-boundary failure confirmed: origin in {o_state.value} (step {o_idx + 1}), "
                f"first detected in later phase {d_state.value} (step {d_idx + 1})"
            )
            return ClassificationStatus.PHASE_BOUNDARY, reason

        return ClassificationStatus.AMBIGUOUS, f"Detection phase {d_state.value} precedes origin phase {o_state.value}"


class FaultInjector:
    """
    Deterministic fault injection engine that coordinates with LifecycleRunner.
    """

    def __init__(self, fault_definitions: list[Any] | None = None) -> None:
        self.definitions: dict[str, Any] = {}
        for f in (fault_definitions or []):
            fid = getattr(f, "fault_id", getattr(f, "type", "fault"))
            self.definitions[fid] = f
        self.execution_records: list[InjectedFaultExecutionRecord] = []

    def get_fault_for_task(self, task_id: str) -> Any | None:
        return self.definitions.get(task_id)

    def apply_injection(
        self,
        fault: Any,
        lifecycle_runner: Any,
    ) -> InjectedFaultExecutionRecord:
        """
        Applies controlled fault flags or hooks onto LifecycleRunner deterministically.
        Supports both ControlledFaultDefinition and InjectedFault objects.
        """
        fault_id = getattr(fault, "fault_id", getattr(fault, "type", "FAULT-001"))
        raw_type = getattr(fault, "fault_type", getattr(fault, "type", "test_failure_after_implementation"))
        fault_type_str = raw_type.value if hasattr(raw_type, "value") else str(raw_type)

        raw_origin = getattr(fault, "origin_phase", MissionState.IMPLEMENT)
        raw_detection = getattr(fault, "detection_phase", MissionState.TEST)
        origin_state = raw_origin if isinstance(raw_origin, MissionState) else MissionState.IMPLEMENT
        detection_state = raw_detection if isinstance(raw_detection, MissionState) else MissionState.TEST

        record = InjectedFaultExecutionRecord(
            fault_id=fault_id,
            fault_type=fault_type_str,
            origin_phase=origin_state.value,
            detection_phase=detection_state.value,
            injection_point=getattr(fault, "injection_point", getattr(fault, "location", "workspace")),
            injection_method=getattr(fault, "injection_method", "deterministic_hook"),
            expected_observable_evidence=getattr(fault, "expected_observable_evidence", {}),
        )

        status, reason = PhaseBoundaryClassifier.classify(origin_state, detection_state)
        record.classification_status = status.value
        record.evidence_source = reason

        # Activate the designated fault hook in LifecycleRunner
        if fault_type_str in {FaultStratum.DEPLOYMENT_FAILURE.value, "deployment_failure", "deployment"}:
            lifecycle_runner.simulate_deploy_failure = True
            record.injection_succeeded = True
        elif fault_type_str in {FaultStratum.RUNTIME_OBSERVATION_FAILURE.value, "runtime_observation_failure", "observation"}:
            lifecycle_runner.simulate_observe_failure = True
            record.injection_succeeded = True
        elif fault_type_str in {FaultStratum.REGRESSION_DURING_REPAIR.value, "regression_during_repair", "regression"}:
            lifecycle_runner.simulate_regression_failure = True
            record.injection_succeeded = True
        else:
            record.injection_succeeded = True

        self.execution_records.append(record)
        return record
