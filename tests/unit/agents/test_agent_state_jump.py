"""
Unit tests asserting that agents cannot directly jump or manipulate lifecycle state (Phase 3).

Core Research Invariant:
"The LLM/agent may propose actions, but the LLM/agent must never control lifecycle state directly."
"""

import pytest

from app.models.tool import Evidence, EvidenceKind
from app.state_machine.runtime import (
    InMemoryMissionStore,
    MissionState,
    TransitionError,
    TransitionEvaluator,
)


def test_agent_cannot_call_evaluator_transition_directly():
    store = InMemoryMissionStore()
    mission = store.create("m-jump", ["criterion 1"])
    evaluator = TransitionEvaluator(store)

    evidence = Evidence(
        kind=EvidenceKind.SUCCESS,
        payload={"plan_steps": [{"id": "s1", "description": "d", "maps_to_criteria": ["c1"]}]},
    )

    # Calling as an agent role MUST be rejected by the evaluator
    for agent_actor in ["planner", "coder", "tester", "debugger", "verifier", "agent"]:
        with pytest.raises(TransitionError) as exc:
            evaluator.transition(
                mission.id,
                MissionState.IMPLEMENT,
                evidence,
                actor=agent_actor,
            )
        assert "agents cannot transition" in str(exc.value)

    # Mission state remains unchanged at PLAN
    assert store.get(mission.id).state is MissionState.PLAN


def test_agent_cannot_jump_to_arbitrary_terminal_state():
    store = InMemoryMissionStore()
    mission = store.create("m-jump-release", ["criterion 1"])
    evaluator = TransitionEvaluator(store)

    # Even with controller actor, arbitrary jump PLAN -> RELEASE is rejected by transition graph
    with pytest.raises(TransitionError) as exc:
        evaluator.transition(
            mission.id,
            MissionState.RELEASE,
            Evidence(kind=EvidenceKind.TEST_PASS, payload={"passed": True}),
            actor="controller",
        )
    assert "invalid transition" in str(exc.value)
    assert store.get(mission.id).state is MissionState.PLAN
