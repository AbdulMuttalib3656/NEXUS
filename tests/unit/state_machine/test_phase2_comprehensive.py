"""
Phase 2 Comprehensive Tests — Deterministic Lifecycle State Machine.

Covers all Phase 2 acceptance criteria:
  1.  Valid transitions — complete lifecycle and recovery paths
  2.  Invalid transitions — explicitly forbidden jumps
  3.  Terminal states — FAILED, CANCELLED, RELEASE, ROLLBACK
  4.  Evidence-gated transitions — present vs. absent evidence
  5.  Retry limits — deterministic budget enforcement
  6.  Persistence — append-only event log
  7.  Reconstructability — rebuild from persisted events
  8.  Agent state-jump protection — agents cannot bypass controller
  9.  Determinism — identical inputs produce identical decisions
  10. (Phase 1 regression is run by the top-level pytest invocation)
"""

from __future__ import annotations

import pytest

from app.models.tool import Evidence, EvidenceKind
from app.state_machine.runtime import (
    TERMINAL,
    InMemoryMissionStore,
    MissionState,
    StateEvent,
    TransitionError,
    TransitionEvaluator,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def ev(kind: EvidenceKind, **payload) -> Evidence:
    return Evidence(kind=kind, payload=payload)


def _new(mission_id: str = "m", max_recovery: int = 3):
    """Return a fresh (store, evaluator, mission_id) triple."""
    store = InMemoryMissionStore()
    store.create(mission_id, ["criterion-a", "criterion-b"])
    evaluator = TransitionEvaluator(store, max_recovery_attempts=max_recovery)
    return store, evaluator, mission_id


def _plan_evidence() -> Evidence:
    return ev(EvidenceKind.SUCCESS, plan_steps=[{"maps_to_criteria": ["criterion-a"]}])


def _impl_evidence() -> Evidence:
    return ev(EvidenceKind.GIT_COMMIT, diff="@@ -1 +1 @@ -old +new")


def _test_pass_evidence() -> Evidence:
    return ev(EvidenceKind.TEST_PASS, failed_count=0, passed_count=5)


def _deploy_evidence() -> Evidence:
    return ev(EvidenceKind.DEPLOYMENT, status="started")


def _observe_evidence() -> Evidence:
    return ev(EvidenceKind.OBSERVATION, stable=True)


def _verify_evidence() -> Evidence:
    return ev(EvidenceKind.TEST_PASS, passed=True, originating_test_passed=True)


def _diagnose_evidence() -> Evidence:
    return ev(EvidenceKind.TEST_FAIL, failed_count=3)


def _repair_evidence() -> Evidence:
    return ev(EvidenceKind.SUCCESS, root_cause_hypothesis="null dereference on line 42")


def _failure_evidence() -> Evidence:
    return ev(EvidenceKind.FAILURE, reason="unrecoverable")


def _advance_to(evaluator: TransitionEvaluator, mid: str, target: MissionState):
    """Drive the mission to the given state along the normal success path."""
    path = [
        (MissionState.IMPLEMENT, _plan_evidence()),
        (MissionState.TEST, _impl_evidence()),
        (MissionState.DEPLOY, _test_pass_evidence()),
        (MissionState.OBSERVE, _deploy_evidence()),
        (MissionState.VERIFY, _observe_evidence()),
        (MissionState.RELEASE, _verify_evidence()),
    ]
    for state, evi in path:
        if evaluator.store.get(mid).state == target:
            break
        evaluator.transition(mid, state, evi)


# ===========================================================================
# 1. VALID TRANSITIONS — complete lifecycle and recovery paths
# ===========================================================================

class TestValidTransitions:
    """Every normal and recovery transition that the spec permits."""

    def test_plan_to_implement(self):
        store, sm, mid = _new()
        m = sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
        assert m.state is MissionState.IMPLEMENT
        assert len(m.events) == 2  # creation + this

    def test_implement_to_test(self):
        store, sm, mid = _new()
        sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
        m = sm.transition(mid, MissionState.TEST, _impl_evidence())
        assert m.state is MissionState.TEST

    def test_test_to_deploy(self):
        store, sm, mid = _new()
        sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
        sm.transition(mid, MissionState.TEST, _impl_evidence())
        m = sm.transition(mid, MissionState.DEPLOY, _test_pass_evidence())
        assert m.state is MissionState.DEPLOY

    def test_deploy_to_observe(self):
        store, sm, mid = _new()
        sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
        sm.transition(mid, MissionState.TEST, _impl_evidence())
        sm.transition(mid, MissionState.DEPLOY, _test_pass_evidence())
        m = sm.transition(mid, MissionState.OBSERVE, _deploy_evidence())
        assert m.state is MissionState.OBSERVE

    def test_observe_to_verify(self):
        store, sm, mid = _new()
        sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
        sm.transition(mid, MissionState.TEST, _impl_evidence())
        sm.transition(mid, MissionState.DEPLOY, _test_pass_evidence())
        sm.transition(mid, MissionState.OBSERVE, _deploy_evidence())
        m = sm.transition(mid, MissionState.VERIFY, _observe_evidence())
        assert m.state is MissionState.VERIFY

    def test_verify_to_release(self):
        store, sm, mid = _new()
        sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
        sm.transition(mid, MissionState.TEST, _impl_evidence())
        sm.transition(mid, MissionState.DEPLOY, _test_pass_evidence())
        sm.transition(mid, MissionState.OBSERVE, _deploy_evidence())
        sm.transition(mid, MissionState.VERIFY, _observe_evidence())
        m = sm.transition(mid, MissionState.RELEASE, _verify_evidence())
        assert m.state is MissionState.RELEASE

    def test_test_to_diagnose(self):
        store, sm, mid = _new()
        sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
        sm.transition(mid, MissionState.TEST, _impl_evidence())
        m = sm.transition(mid, MissionState.DIAGNOSE, _diagnose_evidence())
        assert m.state is MissionState.DIAGNOSE
        assert m.recovery_attempts == 1

    def test_deploy_to_diagnose(self):
        store, sm, mid = _new()
        sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
        sm.transition(mid, MissionState.TEST, _impl_evidence())
        sm.transition(mid, MissionState.DEPLOY, _test_pass_evidence())
        m = sm.transition(mid, MissionState.DIAGNOSE, _failure_evidence())
        assert m.state is MissionState.DIAGNOSE

    def test_observe_to_diagnose(self):
        store, sm, mid = _new()
        sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
        sm.transition(mid, MissionState.TEST, _impl_evidence())
        sm.transition(mid, MissionState.DEPLOY, _test_pass_evidence())
        sm.transition(mid, MissionState.OBSERVE, _deploy_evidence())
        m = sm.transition(mid, MissionState.DIAGNOSE, ev(EvidenceKind.FAILURE, reason="crash"))
        assert m.state is MissionState.DIAGNOSE

    def test_diagnose_to_repair(self):
        store, sm, mid = _new()
        sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
        sm.transition(mid, MissionState.TEST, _impl_evidence())
        sm.transition(mid, MissionState.DIAGNOSE, _diagnose_evidence())
        m = sm.transition(mid, MissionState.REPAIR, _repair_evidence())
        assert m.state is MissionState.REPAIR

    def test_repair_to_verify(self):
        store, sm, mid = _new()
        sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
        sm.transition(mid, MissionState.TEST, _impl_evidence())
        sm.transition(mid, MissionState.DIAGNOSE, _diagnose_evidence())
        sm.transition(mid, MissionState.REPAIR, _repair_evidence())
        m = sm.transition(mid, MissionState.VERIFY, _verify_evidence())
        assert m.state is MissionState.VERIFY

    def test_repair_back_to_diagnose(self):
        store, sm, mid = _new()
        sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
        sm.transition(mid, MissionState.TEST, _impl_evidence())
        sm.transition(mid, MissionState.DIAGNOSE, _diagnose_evidence())
        sm.transition(mid, MissionState.REPAIR, _repair_evidence())
        m = sm.transition(mid, MissionState.DIAGNOSE, ev(EvidenceKind.FAILURE))
        assert m.state is MissionState.DIAGNOSE
        assert m.recovery_attempts == 2

    def test_verify_to_diagnose_recovery_loop(self):
        store, sm, mid = _new()
        sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
        sm.transition(mid, MissionState.TEST, _impl_evidence())
        sm.transition(mid, MissionState.DEPLOY, _test_pass_evidence())
        sm.transition(mid, MissionState.OBSERVE, _deploy_evidence())
        sm.transition(mid, MissionState.VERIFY, _observe_evidence())
        m = sm.transition(mid, MissionState.DIAGNOSE, ev(EvidenceKind.FAILURE, reason="verify failed"))
        assert m.state is MissionState.DIAGNOSE

    def test_plan_to_failed(self):
        store, sm, mid = _new()
        m = sm.transition(mid, MissionState.FAILED, _failure_evidence())
        assert m.state is MissionState.FAILED

    def test_implement_to_failed(self):
        store, sm, mid = _new()
        sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
        m = sm.transition(mid, MissionState.FAILED, _failure_evidence())
        assert m.state is MissionState.FAILED

    def test_diagnose_to_failed(self):
        store, sm, mid = _new()
        sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
        sm.transition(mid, MissionState.TEST, _impl_evidence())
        sm.transition(mid, MissionState.DIAGNOSE, _diagnose_evidence())
        m = sm.transition(mid, MissionState.FAILED, _failure_evidence())
        assert m.state is MissionState.FAILED

    def test_diagnose_to_rollback(self):
        store, sm, mid = _new()
        sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
        sm.transition(mid, MissionState.TEST, _impl_evidence())
        sm.transition(mid, MissionState.DIAGNOSE, _diagnose_evidence())
        m = sm.transition(mid, MissionState.ROLLBACK, _failure_evidence())
        assert m.state is MissionState.ROLLBACK

    def test_repair_to_rollback(self):
        store, sm, mid = _new()
        sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
        sm.transition(mid, MissionState.TEST, _impl_evidence())
        sm.transition(mid, MissionState.DIAGNOSE, _diagnose_evidence())
        sm.transition(mid, MissionState.REPAIR, _repair_evidence())
        m = sm.transition(mid, MissionState.ROLLBACK, _failure_evidence())
        assert m.state is MissionState.ROLLBACK

    def test_verify_to_rollback(self):
        store, sm, mid = _new()
        sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
        sm.transition(mid, MissionState.TEST, _impl_evidence())
        sm.transition(mid, MissionState.DEPLOY, _test_pass_evidence())
        sm.transition(mid, MissionState.OBSERVE, _deploy_evidence())
        sm.transition(mid, MissionState.VERIFY, _observe_evidence())
        m = sm.transition(mid, MissionState.ROLLBACK, _failure_evidence())
        assert m.state is MissionState.ROLLBACK

    def test_cancelled_from_plan(self):
        store, sm, mid = _new()
        m = sm.transition(mid, MissionState.CANCELLED)
        assert m.state is MissionState.CANCELLED

    def test_cancelled_from_implement(self):
        store, sm, mid = _new()
        sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
        m = sm.transition(mid, MissionState.CANCELLED)
        assert m.state is MissionState.CANCELLED

    def test_cancelled_from_test(self):
        store, sm, mid = _new()
        sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
        sm.transition(mid, MissionState.TEST, _impl_evidence())
        m = sm.transition(mid, MissionState.CANCELLED)
        assert m.state is MissionState.CANCELLED

    def test_cancelled_from_deploy(self):
        store, sm, mid = _new()
        sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
        sm.transition(mid, MissionState.TEST, _impl_evidence())
        sm.transition(mid, MissionState.DEPLOY, _test_pass_evidence())
        m = sm.transition(mid, MissionState.CANCELLED)
        assert m.state is MissionState.CANCELLED

    def test_cancelled_from_observe(self):
        store, sm, mid = _new()
        sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
        sm.transition(mid, MissionState.TEST, _impl_evidence())
        sm.transition(mid, MissionState.DEPLOY, _test_pass_evidence())
        sm.transition(mid, MissionState.OBSERVE, _deploy_evidence())
        m = sm.transition(mid, MissionState.CANCELLED)
        assert m.state is MissionState.CANCELLED

    def test_each_event_is_persisted(self):
        """Every valid transition appends exactly one event."""
        store, sm, mid = _new()
        m = store.get(mid)
        assert len(m.events) == 1  # creation event
        sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
        assert len(m.events) == 2
        sm.transition(mid, MissionState.TEST, _impl_evidence())
        assert len(m.events) == 3


# ===========================================================================
# 2. INVALID TRANSITIONS — explicitly forbidden jumps
# ===========================================================================

class TestInvalidTransitions:
    """Transitions not in the spec must be rejected deterministically."""

    def test_plan_to_test_skip_implement(self):
        _, sm, mid = _new()
        with pytest.raises(TransitionError):
            sm.transition(mid, MissionState.TEST, _impl_evidence())
        assert sm.store.get(mid).state is MissionState.PLAN

    def test_plan_to_release(self):
        _, sm, mid = _new()
        with pytest.raises(TransitionError):
            sm.transition(mid, MissionState.RELEASE, _verify_evidence())
        assert sm.store.get(mid).state is MissionState.PLAN

    def test_plan_to_verify(self):
        _, sm, mid = _new()
        with pytest.raises(TransitionError):
            sm.transition(mid, MissionState.VERIFY, _observe_evidence())
        assert sm.store.get(mid).state is MissionState.PLAN

    def test_plan_to_observe(self):
        _, sm, mid = _new()
        with pytest.raises(TransitionError):
            sm.transition(mid, MissionState.OBSERVE, _deploy_evidence())

    def test_plan_to_deploy(self):
        _, sm, mid = _new()
        with pytest.raises(TransitionError):
            sm.transition(mid, MissionState.DEPLOY, _test_pass_evidence())

    def test_plan_to_repair(self):
        _, sm, mid = _new()
        with pytest.raises(TransitionError):
            sm.transition(mid, MissionState.REPAIR, _repair_evidence())

    def test_implement_to_release(self):
        _, sm, mid = _new()
        sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
        with pytest.raises(TransitionError):
            sm.transition(mid, MissionState.RELEASE, _verify_evidence())
        assert sm.store.get(mid).state is MissionState.IMPLEMENT

    def test_implement_to_deploy(self):
        _, sm, mid = _new()
        sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
        with pytest.raises(TransitionError):
            sm.transition(mid, MissionState.DEPLOY, _test_pass_evidence())

    def test_test_to_plan_backwards(self):
        _, sm, mid = _new()
        sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
        sm.transition(mid, MissionState.TEST, _impl_evidence())
        with pytest.raises(TransitionError):
            sm.transition(mid, MissionState.PLAN, _plan_evidence())
        assert sm.store.get(mid).state is MissionState.TEST

    def test_test_to_release_skip_intermediate(self):
        _, sm, mid = _new()
        sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
        sm.transition(mid, MissionState.TEST, _impl_evidence())
        with pytest.raises(TransitionError):
            sm.transition(mid, MissionState.RELEASE, _verify_evidence())

    def test_observe_to_implement_backwards(self):
        _, sm, mid = _new()
        sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
        sm.transition(mid, MissionState.TEST, _impl_evidence())
        sm.transition(mid, MissionState.DEPLOY, _test_pass_evidence())
        sm.transition(mid, MissionState.OBSERVE, _deploy_evidence())
        with pytest.raises(TransitionError):
            sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())

    def test_observe_to_release_skip_verify(self):
        _, sm, mid = _new()
        sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
        sm.transition(mid, MissionState.TEST, _impl_evidence())
        sm.transition(mid, MissionState.DEPLOY, _test_pass_evidence())
        sm.transition(mid, MissionState.OBSERVE, _deploy_evidence())
        with pytest.raises(TransitionError):
            sm.transition(mid, MissionState.RELEASE, _verify_evidence())

    def test_rejected_transition_leaves_state_unchanged(self):
        """After a rejected transition, state must not be mutated."""
        _, sm, mid = _new()
        original_event_count = len(sm.store.get(mid).events)
        with pytest.raises(TransitionError):
            sm.transition(mid, MissionState.RELEASE, _verify_evidence())
        m = sm.store.get(mid)
        assert m.state is MissionState.PLAN
        assert len(m.events) == original_event_count  # no spurious event

    def test_rejected_transition_no_false_event_persisted(self):
        """A failed transition must not append an event to the event log."""
        _, sm, mid = _new()
        sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
        count_before = len(sm.store.get(mid).events)
        with pytest.raises(TransitionError):
            sm.transition(mid, MissionState.RELEASE, _verify_evidence())
        assert len(sm.store.get(mid).events) == count_before


# ===========================================================================
# 3. TERMINAL STATES
# ===========================================================================

class TestTerminalStates:
    """Terminal states must never accept further lifecycle transitions."""

    @pytest.mark.parametrize("terminal", list(TERMINAL))
    def test_terminal_set_contains_correct_states(self, terminal):
        assert terminal in {
            MissionState.RELEASE,
            MissionState.ROLLBACK,
            MissionState.FAILED,
            MissionState.CANCELLED,
        }

    def test_release_is_terminal(self):
        _, sm, mid = _new()
        sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
        sm.transition(mid, MissionState.TEST, _impl_evidence())
        sm.transition(mid, MissionState.DEPLOY, _test_pass_evidence())
        sm.transition(mid, MissionState.OBSERVE, _deploy_evidence())
        sm.transition(mid, MissionState.VERIFY, _observe_evidence())
        sm.transition(mid, MissionState.RELEASE, _verify_evidence())
        m = sm.store.get(mid)
        assert m.terminal is True
        with pytest.raises(TransitionError):
            sm.transition(mid, MissionState.DIAGNOSE, _diagnose_evidence())
        assert sm.store.get(mid).state is MissionState.RELEASE

    def test_failed_is_terminal(self):
        _, sm, mid = _new()
        sm.transition(mid, MissionState.FAILED, _failure_evidence())
        assert sm.store.get(mid).terminal is True
        with pytest.raises(TransitionError):
            sm.transition(mid, MissionState.PLAN, _plan_evidence())

    def test_cancelled_is_terminal(self):
        _, sm, mid = _new()
        sm.transition(mid, MissionState.CANCELLED)
        assert sm.store.get(mid).terminal is True
        with pytest.raises(TransitionError):
            sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())

    def test_rollback_is_terminal(self):
        _, sm, mid = _new()
        sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
        sm.transition(mid, MissionState.TEST, _impl_evidence())
        sm.transition(mid, MissionState.DIAGNOSE, _diagnose_evidence())
        sm.transition(mid, MissionState.ROLLBACK, _failure_evidence())
        assert sm.store.get(mid).terminal is True
        with pytest.raises(TransitionError):
            sm.transition(mid, MissionState.PLAN, _plan_evidence())

    def test_terminal_states_reject_all_normal_transitions(self):
        """Verify every TERMINAL state rejects every possible target state."""
        terminal_factories = {
            MissionState.FAILED: lambda sm, mid: sm.transition(mid, MissionState.FAILED, _failure_evidence()),
            MissionState.CANCELLED: lambda sm, mid: sm.transition(mid, MissionState.CANCELLED),
        }
        for terminal_state, factory in terminal_factories.items():
            _, sm, mid = _new()
            factory(sm, mid)
            for target in MissionState:
                with pytest.raises(TransitionError):
                    sm.transition(mid, target, _plan_evidence())
            assert sm.store.get(mid).state is terminal_state


# ===========================================================================
# 4. EVIDENCE-GATED TRANSITIONS
# ===========================================================================

class TestEvidenceGating:
    """Transitions that require evidence must be rejected without it."""

    def test_implement_requires_success_with_plan_steps(self):
        _, sm, mid = _new()
        # No evidence
        with pytest.raises(TransitionError):
            sm.transition(mid, MissionState.IMPLEMENT, None)
        # Wrong kind
        with pytest.raises(TransitionError):
            sm.transition(mid, MissionState.IMPLEMENT, ev(EvidenceKind.TEST_PASS, failed_count=0))
        # Right kind, missing payload
        with pytest.raises(TransitionError):
            sm.transition(mid, MissionState.IMPLEMENT, ev(EvidenceKind.SUCCESS))
        # Correct
        m = sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
        assert m.state is MissionState.IMPLEMENT

    def test_test_requires_git_commit_with_diff(self):
        _, sm, mid = _new()
        sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
        # No diff in payload
        with pytest.raises(TransitionError):
            sm.transition(mid, MissionState.TEST, ev(EvidenceKind.GIT_COMMIT))
        # Wrong kind
        with pytest.raises(TransitionError):
            sm.transition(mid, MissionState.TEST, ev(EvidenceKind.SUCCESS, diff="x"))
        # Correct
        m = sm.transition(mid, MissionState.TEST, _impl_evidence())
        assert m.state is MissionState.TEST

    def test_deploy_requires_test_pass_zero_failures(self):
        _, sm, mid = _new()
        sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
        sm.transition(mid, MissionState.TEST, _impl_evidence())
        # failed_count > 0
        with pytest.raises(TransitionError):
            sm.transition(mid, MissionState.DEPLOY, ev(EvidenceKind.TEST_PASS, failed_count=2))
        # Wrong kind
        with pytest.raises(TransitionError):
            sm.transition(mid, MissionState.DEPLOY, ev(EvidenceKind.SUCCESS, failed_count=0))
        # None evidence
        with pytest.raises(TransitionError):
            sm.transition(mid, MissionState.DEPLOY, None)
        # Correct
        m = sm.transition(mid, MissionState.DEPLOY, _test_pass_evidence())
        assert m.state is MissionState.DEPLOY

    def test_observe_requires_deployment_started(self):
        _, sm, mid = _new()
        sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
        sm.transition(mid, MissionState.TEST, _impl_evidence())
        sm.transition(mid, MissionState.DEPLOY, _test_pass_evidence())
        # Wrong status
        with pytest.raises(TransitionError):
            sm.transition(mid, MissionState.OBSERVE, ev(EvidenceKind.DEPLOYMENT, status="failed"))
        # Wrong kind
        with pytest.raises(TransitionError):
            sm.transition(mid, MissionState.OBSERVE, ev(EvidenceKind.SUCCESS, status="started"))
        # Correct
        m = sm.transition(mid, MissionState.OBSERVE, _deploy_evidence())
        assert m.state is MissionState.OBSERVE

    def test_verify_requires_observation_stable(self):
        _, sm, mid = _new()
        sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
        sm.transition(mid, MissionState.TEST, _impl_evidence())
        sm.transition(mid, MissionState.DEPLOY, _test_pass_evidence())
        sm.transition(mid, MissionState.OBSERVE, _deploy_evidence())
        # stable=False
        with pytest.raises(TransitionError):
            sm.transition(mid, MissionState.VERIFY, ev(EvidenceKind.OBSERVATION, stable=False))
        # None evidence
        with pytest.raises(TransitionError):
            sm.transition(mid, MissionState.VERIFY, None)
        # Correct (observation stable)
        m = sm.transition(mid, MissionState.VERIFY, _observe_evidence())
        assert m.state is MissionState.VERIFY

    def test_verify_alternate_test_pass_evidence(self):
        """VERIFY also accepts TEST_PASS with originating_test_passed=True."""
        _, sm, mid = _new()
        sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
        sm.transition(mid, MissionState.TEST, _impl_evidence())
        sm.transition(mid, MissionState.DEPLOY, _test_pass_evidence())
        sm.transition(mid, MissionState.OBSERVE, _deploy_evidence())
        m = sm.transition(
            mid, MissionState.VERIFY,
            ev(EvidenceKind.TEST_PASS, originating_test_passed=True),
        )
        assert m.state is MissionState.VERIFY

    def test_diagnose_requires_test_fail_or_failure(self):
        _, sm, mid = _new()
        sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
        sm.transition(mid, MissionState.TEST, _impl_evidence())
        # Wrong kind
        with pytest.raises(TransitionError):
            sm.transition(mid, MissionState.DIAGNOSE, ev(EvidenceKind.SUCCESS))
        # Correct — TEST_FAIL
        m = sm.transition(mid, MissionState.DIAGNOSE, _diagnose_evidence())
        assert m.state is MissionState.DIAGNOSE

    def test_diagnose_accepts_failure_kind(self):
        _, sm, mid = _new()
        sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
        sm.transition(mid, MissionState.TEST, _impl_evidence())
        m = sm.transition(mid, MissionState.DIAGNOSE, ev(EvidenceKind.FAILURE, reason="crash"))
        assert m.state is MissionState.DIAGNOSE

    def test_repair_requires_root_cause_hypothesis(self):
        _, sm, mid = _new()
        sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
        sm.transition(mid, MissionState.TEST, _impl_evidence())
        sm.transition(mid, MissionState.DIAGNOSE, _diagnose_evidence())
        # Missing hypothesis
        with pytest.raises(TransitionError):
            sm.transition(mid, MissionState.REPAIR, ev(EvidenceKind.SUCCESS))
        # Correct
        m = sm.transition(mid, MissionState.REPAIR, _repair_evidence())
        assert m.state is MissionState.REPAIR

    def test_release_requires_test_pass_with_passed_true(self):
        _, sm, mid = _new()
        sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
        sm.transition(mid, MissionState.TEST, _impl_evidence())
        sm.transition(mid, MissionState.DEPLOY, _test_pass_evidence())
        sm.transition(mid, MissionState.OBSERVE, _deploy_evidence())
        sm.transition(mid, MissionState.VERIFY, _observe_evidence())
        # passed=False
        with pytest.raises(TransitionError):
            sm.transition(mid, MissionState.RELEASE, ev(EvidenceKind.TEST_PASS, passed=False))
        # Wrong kind
        with pytest.raises(TransitionError):
            sm.transition(mid, MissionState.RELEASE, ev(EvidenceKind.SUCCESS, passed=True))
        # Correct
        m = sm.transition(mid, MissionState.RELEASE, _verify_evidence())
        assert m.state is MissionState.RELEASE

    def test_agent_textual_claim_cannot_substitute_for_evidence(self):
        """
        Core research requirement: an agent saying 'Tests passed' must not
        satisfy evidence gates. The controller checks structured Evidence only.
        """
        _, sm, mid = _new()
        sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
        sm.transition(mid, MissionState.TEST, _impl_evidence())
        # Agent provides no structured evidence — only None
        with pytest.raises(TransitionError, match=".*evidence.*|.*missing.*|.*required.*"):
            sm.transition(mid, MissionState.DEPLOY, None)
        # State must remain TEST, not DEPLOY
        assert sm.store.get(mid).state is MissionState.TEST

    def test_wrong_evidence_kind_rejected(self):
        """Even structurally valid Evidence with the wrong kind is rejected."""
        _, sm, mid = _new()
        # IMPLEMENT needs SUCCESS+plan_steps; OBSERVATION kind must not work
        with pytest.raises(TransitionError):
            sm.transition(
                mid, MissionState.IMPLEMENT,
                ev(EvidenceKind.OBSERVATION, stable=True, plan_steps=[{"criterion": "x"}]),
            )


# ===========================================================================
# 5. RETRY LIMITS
# ===========================================================================

class TestRetryLimits:
    """The retry budget must be deterministic and enforced by the controller."""

    def test_retry_starts_at_zero(self):
        store, sm, mid = _new(max_recovery=3)
        assert store.get(mid).recovery_attempts == 0

    def test_each_diagnose_increments_counter(self):
        store, sm, mid = _new(max_recovery=3)
        sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
        sm.transition(mid, MissionState.TEST, _impl_evidence())
        sm.transition(mid, MissionState.DIAGNOSE, _diagnose_evidence())
        assert store.get(mid).recovery_attempts == 1
        sm.transition(mid, MissionState.REPAIR, _repair_evidence())
        sm.transition(mid, MissionState.DIAGNOSE, ev(EvidenceKind.FAILURE))
        assert store.get(mid).recovery_attempts == 2

    def test_retry_within_budget_succeeds(self):
        store, sm, mid = _new(max_recovery=3)
        sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
        sm.transition(mid, MissionState.TEST, _impl_evidence())
        for _ in range(2):
            sm.transition(mid, MissionState.DIAGNOSE, _diagnose_evidence())
            sm.transition(mid, MissionState.REPAIR, _repair_evidence())
        # Still within budget (2 of 3 used)
        m = sm.transition(mid, MissionState.DIAGNOSE, ev(EvidenceKind.FAILURE))
        assert m.recovery_attempts == 3
        assert m.state is MissionState.DIAGNOSE  # still allowed at limit exactly

    def test_retry_exhaustion_forces_rollback(self):
        store, sm, mid = _new(max_recovery=3)
        sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
        sm.transition(mid, MissionState.TEST, _impl_evidence())
        # Use up the full budget (3 DIAGNOSE entries)
        sm.transition(mid, MissionState.DIAGNOSE, _diagnose_evidence())
        for _ in range(2):
            sm.transition(mid, MissionState.REPAIR, _repair_evidence())
            sm.transition(mid, MissionState.DIAGNOSE, ev(EvidenceKind.FAILURE))
        # 4th attempt — must force ROLLBACK
        m = sm.transition(mid, MissionState.DIAGNOSE, ev(EvidenceKind.FAILURE))
        assert m.state is MissionState.ROLLBACK

    def test_budget_1_forces_rollback_on_second_diagnose(self):
        store, sm, mid = _new(max_recovery=1)
        sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
        sm.transition(mid, MissionState.TEST, _impl_evidence())
        sm.transition(mid, MissionState.DIAGNOSE, _diagnose_evidence())
        sm.transition(mid, MissionState.REPAIR, _repair_evidence())
        m = sm.transition(mid, MissionState.DIAGNOSE, ev(EvidenceKind.FAILURE))
        assert m.state is MissionState.ROLLBACK

    def test_controller_determines_retry_not_agent(self):
        """
        The controller, not the agent, decides when the retry budget is
        exhausted. An agent cannot pass a custom budget as an argument.
        """
        store, sm, mid = _new(max_recovery=1)
        sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
        sm.transition(mid, MissionState.TEST, _impl_evidence())
        sm.transition(mid, MissionState.DIAGNOSE, _diagnose_evidence())
        sm.transition(mid, MissionState.REPAIR, _repair_evidence())
        # Pretend "agent" tries to force a DIAGNOSE anyway — the controller
        # must enforce ROLLBACK regardless of the actor=controller label.
        m = sm.transition(mid, MissionState.DIAGNOSE, ev(EvidenceKind.FAILURE), actor="controller")
        # Budget exhausted → controller auto-routes to ROLLBACK
        assert m.state is MissionState.ROLLBACK


# ===========================================================================
# 6. PERSISTENCE — append-only event log
# ===========================================================================

class TestPersistence:
    """Events must be append-only and contain enough information to reconstruct state."""

    def test_creation_appends_initial_event(self):
        store, _, mid = _new()
        m = store.get(mid)
        assert len(m.events) == 1
        ev0 = m.events[0]
        assert ev0.sequence == 1
        assert ev0.from_state is None
        assert ev0.to_state is MissionState.PLAN

    def test_each_transition_appends_one_event(self):
        store, sm, mid = _new()
        sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
        sm.transition(mid, MissionState.TEST, _impl_evidence())
        m = store.get(mid)
        assert len(m.events) == 3  # create + implement + test

    def test_event_sequence_monotonically_increasing(self):
        store, sm, mid = _new()
        sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
        sm.transition(mid, MissionState.TEST, _impl_evidence())
        events = store.get(mid).events
        seqs = [e.sequence for e in events]
        assert seqs == sorted(seqs)
        assert seqs == list(range(1, len(seqs) + 1))

    def test_event_records_from_and_to_states(self):
        store, sm, mid = _new()
        sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
        ev1 = store.get(mid).events[1]
        assert ev1.from_state is MissionState.PLAN
        assert ev1.to_state is MissionState.IMPLEMENT

    def test_event_records_evidence_payload(self):
        store, sm, mid = _new()
        evi = _plan_evidence()
        sm.transition(mid, MissionState.IMPLEMENT, evi)
        recorded = store.get(mid).events[1].evidence
        assert recorded is not None
        assert recorded["kind"] == EvidenceKind.SUCCESS.value
        assert "plan_steps" in recorded["payload"]

    def test_rejected_transition_does_not_append_event(self):
        store, sm, mid = _new()
        count_before = len(store.get(mid).events)
        with pytest.raises(TransitionError):
            sm.transition(mid, MissionState.RELEASE, _verify_evidence())
        assert len(store.get(mid).events) == count_before

    def test_events_are_ordered_chronologically(self):
        store, sm, mid = _new()
        sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
        sm.transition(mid, MissionState.TEST, _impl_evidence())
        sm.transition(mid, MissionState.DEPLOY, _test_pass_evidence())
        events = store.get(mid).events
        states = [e.to_state for e in events]
        assert states == [
            MissionState.PLAN,
            MissionState.IMPLEMENT,
            MissionState.TEST,
            MissionState.DEPLOY,
        ]

    def test_event_has_reason_field(self):
        store, sm, mid = _new()
        sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
        assert store.get(mid).events[1].reason  # non-empty reason

    def test_cancelled_event_persisted_without_evidence(self):
        store, sm, mid = _new()
        sm.transition(mid, MissionState.CANCELLED)
        ev_cancel = store.get(mid).events[-1]
        assert ev_cancel.to_state is MissionState.CANCELLED
        # Evidence may be None for cancellation — that's acceptable
        # but the event itself must exist
        assert ev_cancel is not None


# ===========================================================================
# 7. RECONSTRUCTABILITY
# ===========================================================================

class TestReconstructability:
    """Discarding and rebuilding a controller must yield identical state."""

    def test_reconstruct_after_happy_path(self):
        store, sm, mid = _new()
        sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
        sm.transition(mid, MissionState.TEST, _impl_evidence())
        sm.transition(mid, MissionState.DEPLOY, _test_pass_evidence())
        sm.transition(mid, MissionState.OBSERVE, _deploy_evidence())
        sm.transition(mid, MissionState.VERIFY, _observe_evidence())
        sm.transition(mid, MissionState.RELEASE, _verify_evidence())

        rebuilt = store.reconstruct(mid)
        assert rebuilt.state is MissionState.RELEASE
        assert len(rebuilt.events) == len(store.get(mid).events)

    def test_reconstruct_preserves_recovery_attempts(self):
        store, sm, mid = _new()
        sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
        sm.transition(mid, MissionState.TEST, _impl_evidence())
        sm.transition(mid, MissionState.DIAGNOSE, _diagnose_evidence())
        sm.transition(mid, MissionState.REPAIR, _repair_evidence())
        sm.transition(mid, MissionState.DIAGNOSE, ev(EvidenceKind.FAILURE))

        rebuilt = store.reconstruct(mid)
        assert rebuilt.recovery_attempts == 2
        assert rebuilt.state is MissionState.DIAGNOSE

    def test_reconstruct_independent_of_original(self):
        """Modifying the reconstruction must not affect the original."""
        store, sm, mid = _new()
        sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())

        rebuilt = store.reconstruct(mid)
        # Mutate the rebuilt copy
        rebuilt.events.append(  # type: ignore[attr-defined]
            StateEvent(999, MissionState.IMPLEMENT, MissionState.FAILED, "injected", None)
        )
        # Original must be unchanged
        original = store.get(mid)
        assert len(original.events) == 2

    def test_reconstruct_state_matches_original_at_terminal(self):
        store, sm, mid = _new()
        sm.transition(mid, MissionState.FAILED, _failure_evidence())
        rebuilt = store.reconstruct(mid)
        assert rebuilt.state is MissionState.FAILED
        assert rebuilt.terminal is True

    def test_reconstruct_after_rollback(self):
        store, sm, mid = _new()
        sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
        sm.transition(mid, MissionState.TEST, _impl_evidence())
        sm.transition(mid, MissionState.DIAGNOSE, _diagnose_evidence())
        sm.transition(mid, MissionState.ROLLBACK, _failure_evidence())
        rebuilt = store.reconstruct(mid)
        assert rebuilt.state is MissionState.ROLLBACK
        assert rebuilt.terminal is True

    def test_reconstructed_state_is_not_liveness_dependent(self):
        """The controller can be discarded and rebuilt without LLM memory."""
        store, sm, mid = _new()
        sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
        sm.transition(mid, MissionState.TEST, _impl_evidence())

        # Simulate discarding the evaluator instance
        del sm

        # Rebuild evaluator from the same store
        new_evaluator = TransitionEvaluator(store)
        rebuilt = store.reconstruct(mid)
        assert rebuilt.state is MissionState.TEST
        # And continue: the new evaluator must work with existing store
        new_evaluator.transition(mid, MissionState.DEPLOY, _test_pass_evidence())
        assert store.get(mid).state is MissionState.DEPLOY


# ===========================================================================
# 8. AGENT STATE-JUMP PROTECTION
# ===========================================================================

class TestAgentStateJumpProtection:
    """Agents must not be able to bypass the controller."""

    def test_agent_actor_rejected(self):
        _, sm, mid = _new()
        with pytest.raises(TransitionError, match=".*agent.*"):
            sm.transition(
                mid, MissionState.IMPLEMENT, _plan_evidence(), actor="planner"
            )
        assert sm.store.get(mid).state is MissionState.PLAN

    def test_unknown_actor_rejected(self):
        _, sm, mid = _new()
        with pytest.raises(TransitionError):
            sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence(), actor="external_service")

    def test_agent_cannot_jump_to_release(self):
        _, sm, mid = _new()
        with pytest.raises(TransitionError):
            sm.transition(mid, MissionState.RELEASE, _verify_evidence(), actor="verifier")
        assert sm.store.get(mid).state is MissionState.PLAN

    def test_agent_cannot_jump_to_rollback(self):
        _, sm, mid = _new()
        with pytest.raises(TransitionError):
            sm.transition(mid, MissionState.ROLLBACK, _failure_evidence(), actor="debugger")

    def test_agent_coder_cannot_skip_to_deploy(self):
        _, sm, mid = _new()
        sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
        with pytest.raises(TransitionError):
            sm.transition(mid, MissionState.DEPLOY, _test_pass_evidence(), actor="coder")

    def test_agent_cannot_forge_terminal_transition(self):
        """An agent actor label must be rejected before any state or evidence checks."""
        _, sm, mid = _new()
        for actor in ("planner", "coder", "tester", "debugger", "verifier", ""):
            with pytest.raises(TransitionError):
                sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence(), actor=actor)

    def test_state_unchanged_after_agent_attempt(self):
        _, sm, mid = _new()
        sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
        with pytest.raises(TransitionError):
            sm.transition(mid, MissionState.TEST, _impl_evidence(), actor="coder")
        assert sm.store.get(mid).state is MissionState.IMPLEMENT

    def test_no_event_appended_for_agent_attempt(self):
        _, sm, mid = _new()
        count_before = len(sm.store.get(mid).events)
        with pytest.raises(TransitionError):
            sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence(), actor="planner")
        assert len(sm.store.get(mid).events) == count_before


# ===========================================================================
# 9. DETERMINISM
# ===========================================================================

class TestDeterminism:
    """Identical inputs must produce identical transition decisions."""

    def test_same_input_same_decision_allowed(self):
        results = []
        for _ in range(5):
            _, sm, mid = _new()
            try:
                sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
                results.append("allowed")
            except TransitionError:
                results.append("rejected")
        assert all(r == "allowed" for r in results)

    def test_same_input_same_decision_rejected(self):
        results = []
        for _ in range(5):
            _, sm, mid = _new()
            try:
                sm.transition(mid, MissionState.RELEASE, _verify_evidence())
                results.append("allowed")
            except TransitionError:
                results.append("rejected")
        assert all(r == "rejected" for r in results)

    def test_missing_evidence_always_rejected(self):
        for _ in range(5):
            _, sm, mid = _new()
            with pytest.raises(TransitionError):
                sm.transition(mid, MissionState.IMPLEMENT, None)

    def test_retry_exhaustion_deterministic(self):
        """Budget exhaustion must always route to ROLLBACK, not randomly vary."""
        for _ in range(3):
            _, sm, mid = _new(max_recovery=1)
            sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
            sm.transition(mid, MissionState.TEST, _impl_evidence())
            sm.transition(mid, MissionState.DIAGNOSE, _diagnose_evidence())
            sm.transition(mid, MissionState.REPAIR, _repair_evidence())
            m = sm.transition(mid, MissionState.DIAGNOSE, ev(EvidenceKind.FAILURE))
            assert m.state is MissionState.ROLLBACK

    def test_no_llm_call_required_for_structural_legality(self):
        """
        The transition graph and evidence checks are pure deterministic Python;
        no external call is required. We validate by ensuring the controller
        API returns synchronously without any mock/patch.
        """
        _, sm, mid = _new()
        # Pure deterministic — should complete instantly with no I/O
        sm.transition(mid, MissionState.IMPLEMENT, _plan_evidence())
        assert sm.store.get(mid).state is MissionState.IMPLEMENT

    def test_12_states_defined(self):
        """Verify the spec's 12 states are all present in MissionState."""
        expected = {
            "PLAN", "IMPLEMENT", "TEST", "DEPLOY", "OBSERVE",
            "VERIFY", "RELEASE", "DIAGNOSE", "REPAIR", "ROLLBACK",
            "FAILED", "CANCELLED",
        }
        actual = {s.value for s in MissionState}
        assert actual == expected

    def test_4_terminal_states_defined(self):
        assert len(TERMINAL) == 4
        assert TERMINAL == frozenset({
            MissionState.RELEASE,
            MissionState.ROLLBACK,
            MissionState.FAILED,
            MissionState.CANCELLED,
        })
