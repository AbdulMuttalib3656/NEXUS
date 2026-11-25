"""
Verifier Agent implementation (Phase 3).

Responsible for:
- Independently evaluating whether implementation/repairs satisfy mission acceptance criteria
- Re-running agent-visible tests
- Strictly read-only: cannot modify code, write files, or create git commits
- NOT the benchmark hidden evaluator (audit requirement D-014)

Source: docs/12-agent-contracts.md §Verifier, docs/05-ai-specification.md
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.agents.base import AgentBase
from app.models.agent import AgentContext, AgentOutput, AgentRole
from app.models.llm import LLMRequest, Message
from app.models.tool import Evidence, EvidenceKind

_PROMPT_PATH = Path(__file__).parent / "prompts" / "verifier_v1.md"


def _load_prompt() -> str:
    if _PROMPT_PATH.exists():
        return _PROMPT_PATH.read_text(encoding="utf-8")
    return "You are the Verifier agent. Review evidence and determine if acceptance criteria are met."


class VerifierAgent(AgentBase):
    """
    Verifier agent for the VERIFY phase.
    """

    role = AgentRole.VERIFIER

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
                    "passed": {"type": "boolean"},
                    "evidence_reviewed": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                    "notes": {"type": "string"},
                },
                "required": ["passed", "evidence_reviewed", "notes"],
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

        if "passed" not in data:
            return AgentOutput(
                agent=self.role,
                mission_id=context.mission_id,
                summary="Verifier failed to produce a valid pass/fail decision",
                errors=["Missing 'passed' boolean in Verifier output"],
                structured_result=data,
            )

        passed = bool(data.get("passed", False))
        evidence_reviewed = data.get("evidence_reviewed", [])
        notes = data.get("notes", "")

        # Deterministic verification checks on actual evidence (docs/08-security-specification.md)
        has_test_pass = False
        latest_test_payload = {}
        for ev in context.prior_evidence:
            if ev.kind is EvidenceKind.TEST_PASS:
                has_test_pass = True
                latest_test_payload = ev.payload

        manifest = context.mission_digest.get("workspace_manifest", {})
        source_files = manifest.get("source_files", [])

        # Only enforce prior evidence check if prior_evidence was actually provided
        if passed and context.prior_evidence and not has_test_pass:
            passed = False
            notes = "Verification rejected: no successful test execution evidence found in mission history."
        elif passed and has_test_pass:
            has_pass_signal = (
                latest_test_payload.get("passed_count", 0) > 0
                or latest_test_payload.get("originating_test_passed") is True
            )
            if not has_pass_signal:
                passed = False
                notes = "Verification rejected: test evidence contains zero passing assertions."
            elif latest_test_payload.get("failed_count", 0) > 0:
                passed = False
                notes = f"Verification rejected: test execution contains {latest_test_payload.get('failed_count')} failures."
        if passed and manifest and manifest.get("total_files", 0) > 0 and not source_files:
            passed = False
            notes = "Verification rejected: workspace contains no executable source files."

        if passed:
            evidence = Evidence(
                kind=EvidenceKind.TEST_PASS,
                payload={
                    "passed": True,
                    "evidence_reviewed": evidence_reviewed,
                    "notes": notes,
                },
            )
            summary = "Verification succeeded: all criteria met"
        else:
            evidence = Evidence(
                kind=EvidenceKind.TEST_FAIL,
                payload={
                    "passed": False,
                    "evidence_reviewed": evidence_reviewed,
                    "notes": notes,
                },
            )
            summary = f"Verification failed: {notes}"

        return AgentOutput(
            agent=self.role,
            mission_id=context.mission_id,
            summary=summary,
            structured_result=data,
            evidence=[evidence],
        )
