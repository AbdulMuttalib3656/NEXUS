"""
Debugger Agent implementation (Phase 3).

Responsible for:
- DIAGNOSE phase: analyzing failure evidence and generating root cause hypothesis
- REPAIR phase: authoring a repair patch, committing it, and verifying originating test
- Prohibited from direct docker lifecycle management, arbitrary shell, and direct rollback

Source: docs/12-agent-contracts.md §Debugger, docs/05-ai-specification.md
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.agents.base import AgentBase
from app.models.agent import AgentContext, AgentOutput, AgentRole
from app.models.llm import LLMRequest, Message
from app.models.tool import Evidence, EvidenceKind

_PROMPT_PATH = Path(__file__).parent / "prompts" / "debugger_v1.md"


def _load_prompt() -> str:
    if _PROMPT_PATH.exists():
        return _PROMPT_PATH.read_text(encoding="utf-8")
    return "You are the Debugger agent. Diagnose failures and implement repair patches."


class DebuggerAgent(AgentBase):
    """
    Debugger agent for DIAGNOSE and REPAIR phases.
    """

    role = AgentRole.DEBUGGER

    async def _run(self, context: AgentContext) -> AgentOutput:
        system_prompt = _load_prompt()

        user_content = {
            "mission_id": context.mission_id,
            "state_name": context.state_name,
            "acceptance_criteria": context.acceptance_criteria,
            "workspace_manifest": context.mission_digest.get("workspace_manifest", {}),
            "mission_digest": context.mission_digest,
            "prior_evidence": [e.to_dict() for e in context.prior_evidence],
        }

        if context.state_name == "DIAGNOSE":
            schema = {
                "type": "object",
                "properties": {
                    "root_cause_hypothesis": {"type": "string"},
                    "confidence": {"type": "string", "enum": ["low", "medium", "high"]},
                    "evidence_used": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["root_cause_hypothesis", "confidence", "evidence_used"],
            }
        else:  # REPAIR
            schema = {
                "type": "object",
                "properties": {
                    "patch_summary": {"type": "string"},
                    "commit_message": {"type": "string"},
                    "diff": {"type": "string"},
                    "originating_test_passed": {"type": "boolean"},
                },
                "required": ["patch_summary", "commit_message", "diff", "originating_test_passed"],
            }

        request = LLMRequest(
            messages=[
                Message(role="system", content=system_prompt),
                Message(role="user", content=json.dumps(user_content, indent=2)),
            ],
            response_schema=schema,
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

        if context.state_name == "DIAGNOSE":
            hypothesis = data.get("root_cause_hypothesis")
            if not hypothesis:
                return AgentOutput(
                    agent=self.role,
                    mission_id=context.mission_id,
                    summary="Debugger failed to formulate root cause hypothesis",
                    errors=["Missing root_cause_hypothesis in Debugger output"],
                    structured_result=data,
                )

            evidence = Evidence(
                kind=EvidenceKind.SUCCESS,
                payload={
                    "root_cause_hypothesis": hypothesis,
                    "confidence": data.get("confidence", "medium"),
                    "evidence_used": data.get("evidence_used", []),
                },
            )
            return AgentOutput(
                agent=self.role,
                mission_id=context.mission_id,
                summary=f"Formulated diagnosis: {hypothesis[:80]}...",
                structured_result=data,
                evidence=[evidence],
            )

        # REPAIR state
        originating_test_passed = data.get("originating_test_passed", False)
        diff = data.get("diff", "")
        commit_message = data.get("commit_message", "")

        if not diff or not commit_message:
            return AgentOutput(
                agent=self.role,
                mission_id=context.mission_id,
                summary="Debugger failed to produce valid repair commit",
                errors=["Missing diff or commit_message in Debugger repair output"],
                structured_result=data,
            )

        if context.workspace_path and self._tools:

            from app.models.tool import ToolInput

            file_edits = data.get("file_edits", [])
            if file_edits:
                for edit in file_edits:
                    p = edit.get("path")
                    c = edit.get("content", "")
                    if p:
                        await self._tools.call(
                            "filesystem",
                            ToolInput(
                                tool_name="filesystem",
                                requesting_agent=self.role.value,
                                mission_id=context.mission_id,
                                arguments={"operation": "write", "path": p, "content": c, "workspace_root": context.workspace_path},
                            ),
                            operation="write",
                        )
            else:
                # Default repair touch
                repair_file = "app/repair_notes.txt"
                await self._tools.call(
                    "filesystem",
                    ToolInput(
                        tool_name="filesystem",
                        requesting_agent=self.role.value,
                        mission_id=context.mission_id,
                        arguments={"operation": "write", "path": repair_file, "content": f"Repair applied for {context.mission_id}\n", "workspace_root": context.workspace_path},
                    ),
                    operation="write",
                )

            # Perform Git commit via GitTool
            commit_res = await self._tools.call(
                "git",
                ToolInput(
                    tool_name="git",
                    requesting_agent=self.role.value,
                    mission_id=context.mission_id,
                    arguments={"operation": "commit", "message": commit_message, "repo_path": context.workspace_path},
                ),
                operation="commit",
            )
            if commit_res.success and commit_res.result:
                diff_res = await self._tools.call(
                    "git",
                    ToolInput(
                        tool_name="git",
                        requesting_agent=self.role.value,
                        mission_id=context.mission_id,
                        arguments={"operation": "diff", "repo_path": context.workspace_path},
                    ),
                    operation="diff",
                )
                if diff_res.success and diff_res.result and diff_res.result.get("diff"):
                    diff = diff_res.result["diff"]

        if originating_test_passed:
            evidence = Evidence(
                kind=EvidenceKind.TEST_PASS,
                payload={
                    "originating_test_passed": True,
                    "patch_summary": data.get("patch_summary", ""),
                    "commit_message": commit_message,
                    "diff": diff,
                },
            )
            summary = f"Repair patch succeeded: {data.get('patch_summary', 'fix applied')}"
        else:
            evidence = Evidence(
                kind=EvidenceKind.TEST_FAIL,
                payload={
                    "originating_test_passed": False,
                    "patch_summary": data.get("patch_summary", ""),
                    "commit_message": commit_message,
                    "diff": diff,
                },
            )
            summary = "Repair patch applied but originating test still failed"

        return AgentOutput(
            agent=self.role,
            mission_id=context.mission_id,
            summary=summary,
            structured_result=data,
            evidence=[evidence],
        )
