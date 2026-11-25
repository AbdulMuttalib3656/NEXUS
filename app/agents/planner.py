"""
Planner Agent implementation (Phase 3).

Responsible for:
- Analyzing mission acceptance criteria and repository structure
- Generating an ordered, criterion-mapped implementation plan
- Strictly read-only: prohibited from modifying code, writing files, or committing

Source: docs/12-agent-contracts.md §Planner, docs/05-ai-specification.md
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.agents.base import AgentBase
from app.models.agent import AgentContext, AgentOutput, AgentRole
from app.models.llm import LLMRequest, Message
from app.models.tool import Evidence, EvidenceKind

_PROMPT_PATH = Path(__file__).parent / "prompts" / "planner_v1.md"


def _load_prompt() -> str:
    if _PROMPT_PATH.exists():
        return _PROMPT_PATH.read_text(encoding="utf-8")
    return "You are the Planner agent. Produce plan_steps mapped to acceptance criteria."


class PlannerAgent(AgentBase):
    """
    Planner agent for the PLAN phase.
    """

    role = AgentRole.PLANNER

    async def _run(self, context: AgentContext) -> AgentOutput:
        system_prompt = _load_prompt()

        user_content = {
            "mission_id": context.mission_id,
            "acceptance_criteria": context.acceptance_criteria,
            "workspace_manifest": context.mission_digest.get("workspace_manifest", {}),
            "mission_digest": context.mission_digest,
            "prior_evidence": [e.to_dict() for e in context.prior_evidence],
        }

        request = LLMRequest(
            messages=[
                Message(role="system", content=system_prompt),
                Message(role="user", content=json.dumps(user_content, indent=2)),
            ],
            response_schema={
                "type": "object",
                "properties": {
                    "plan_steps": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "id": {"type": "string"},
                                "description": {"type": "string"},
                                "maps_to_criteria": {
                                    "type": "array",
                                    "items": {"type": "string"},
                                },
                            },
                            "required": ["id", "description", "maps_to_criteria"],
                        },
                    },
                    "risk_notes": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                },
                "required": ["plan_steps"],
            },
        )

        response = await self._llm.complete(request)

        data: dict[str, Any] = {}
        if response.structured_output:
            data = response.structured_output
        elif response.content:
            try:
                data = json.loads(response.content)
            except json.JSONDecodeError:
                data = {}

        plan_steps = data.get("plan_steps")
        risk_notes = data.get("risk_notes", [])

        if not plan_steps or not isinstance(plan_steps, list):
            return AgentOutput(
                agent=self.role,
                mission_id=context.mission_id,
                summary="Planner failed to produce valid plan steps",
                errors=["No valid plan_steps returned by LLM"],
                structured_result=data,
            )

        evidence = Evidence(
            kind=EvidenceKind.SUCCESS,
            payload={
                "plan_steps": plan_steps,
                "risk_notes": risk_notes,
                "criteria_covered": context.acceptance_criteria,
            },
        )

        return AgentOutput(
            agent=self.role,
            mission_id=context.mission_id,
            summary=f"Produced plan with {len(plan_steps)} steps",
            structured_result={
                "plan_steps": plan_steps,
                "risk_notes": risk_notes,
            },
            evidence=[evidence],
        )
