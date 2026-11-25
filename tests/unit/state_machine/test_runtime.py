import pytest

from app.models.tool import Evidence, EvidenceKind
from app.state_machine.runtime import (
    InMemoryMissionStore,
    MissionState,
    TransitionError,
    TransitionEvaluator,
)


def e(kind, **payload): return Evidence(kind=kind, payload=payload)
def machine():
    store = InMemoryMissionStore(); store.create("m", ["criterion"]); return store, TransitionEvaluator(store)

def test_happy_path_and_reconstructability():
    store, sm = machine()
    sm.transition("m", MissionState.IMPLEMENT, e(EvidenceKind.SUCCESS, plan_steps=[{"maps_to_criteria":["criterion"]}]))
    sm.transition("m", MissionState.TEST, e(EvidenceKind.GIT_COMMIT, diff="x"))
    sm.transition("m", MissionState.DEPLOY, e(EvidenceKind.TEST_PASS, failed_count=0))
    sm.transition("m", MissionState.OBSERVE, e(EvidenceKind.DEPLOYMENT, status="started"))
    sm.transition("m", MissionState.VERIFY, e(EvidenceKind.OBSERVATION, stable=True))
    sm.transition("m", MissionState.RELEASE, e(EvidenceKind.TEST_PASS, passed=True))
    rebuilt = store.reconstruct("m")
    assert rebuilt.state is MissionState.RELEASE and len(rebuilt.events) == 7

def test_invalid_agent_terminal_and_missing_evidence_rejected():
    store, sm = machine()
    with pytest.raises(TransitionError): sm.transition("m", MissionState.TEST, e(EvidenceKind.SUCCESS))
    with pytest.raises(TransitionError): sm.transition("m", MissionState.IMPLEMENT, None)
    with pytest.raises(TransitionError): sm.transition("m", MissionState.IMPLEMENT, e(EvidenceKind.SUCCESS, plan_steps=[1]), actor="planner")
    sm.transition("m", MissionState.CANCELLED)
    with pytest.raises(TransitionError): sm.transition("m", MissionState.PLAN, e(EvidenceKind.SUCCESS))

def test_recovery_limit_forces_rollback():
    store, sm = machine(); sm.transition("m", MissionState.IMPLEMENT, e(EvidenceKind.SUCCESS, plan_steps=[1])); sm.transition("m", MissionState.TEST, e(EvidenceKind.GIT_COMMIT, diff="x"))
    sm.transition("m", MissionState.DIAGNOSE, e(EvidenceKind.TEST_FAIL, failed_count=1))
    for _ in range(2):
        sm.transition("m", MissionState.REPAIR, e(EvidenceKind.SUCCESS, root_cause_hypothesis="x")); sm.transition("m", MissionState.DIAGNOSE, e(EvidenceKind.FAILURE))
    sm.transition("m", MissionState.REPAIR, e(EvidenceKind.SUCCESS, root_cause_hypothesis="x")); sm.transition("m", MissionState.DIAGNOSE, e(EvidenceKind.FAILURE))
    assert store.get("m").state is MissionState.ROLLBACK
